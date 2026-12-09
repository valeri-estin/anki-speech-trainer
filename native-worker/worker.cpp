#define MINIAUDIO_IMPLEMENTATION
#define MA_NO_DECODING
#define MA_NO_ENCODING
#define MA_NO_ENGINE
#include "miniaudio.h"
#include "whisper.h"
#include <nlohmann/json.hpp>

#include <array>
#include <atomic>
#include <chrono>
#include <iostream>
#include <memory>
#include <mutex>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

using Json = nlohmann::json;
using Clock = std::chrono::steady_clock;
using namespace std::chrono_literals;

namespace {
constexpr int rate = 16000;
constexpr int frame_size = 512;  // Silero's 32 ms inference window at 16 kHz.
constexpr int pre_roll_frames = 10;
constexpr int capacity = rate;
constexpr int protocol = 2;

struct Capture {
    std::array<float, capacity> samples{};
    std::atomic<unsigned> write{0};
    std::atomic<unsigned> read{0};
    std::atomic<bool> overrun{false};

    static void callback(ma_device* device, void*, const void* input, ma_uint32 frames) {
        auto& self = *static_cast<Capture*>(device->pUserData);
        if (!input) return;
        const auto* pcm = static_cast<const float*>(input);
        const auto position = self.write.load(std::memory_order_relaxed);
        if (frames > capacity - (position - self.read.load(std::memory_order_acquire))) {
            self.overrun = true;
            return;
        }
        for (unsigned i = 0; i < frames; ++i) self.samples[(position + i) % capacity] = pcm[i];
        self.write.store(position + frames, std::memory_order_release);
    }

    bool next(std::array<float, frame_size>& frame) {
        const auto position = read.load(std::memory_order_relaxed);
        if (write.load(std::memory_order_acquire) - position < frame_size) return false;
        for (unsigned i = 0; i < frame.size(); ++i) frame[i] = samples[(position + i) % capacity];
        read.store(position + frame_size, std::memory_order_release);
        return true;
    }
};

class AudioContext {
public:
    AudioContext() {
        if (ma_context_init(nullptr, 0, nullptr, &context) != MA_SUCCESS)
            throw std::runtime_error("microphone_unavailable");
    }

    ~AudioContext() { ma_context_uninit(&context); }
    AudioContext(const AudioContext&) = delete;
    AudioContext& operator=(const AudioContext&) = delete;

    std::pair<ma_device_info*, ma_uint32> devices() {
        ma_device_info* capture_devices = nullptr;
        ma_uint32 count = 0;
        if (ma_context_get_devices(&context, nullptr, nullptr, &capture_devices, &count)
            != MA_SUCCESS)
            throw std::runtime_error("microphone_unavailable");
        return {capture_devices, count};
    }

    ma_context context{};
};

std::vector<float> capture(whisper_vad_context* vad, int silence_ms, int max_seconds,
                           const std::atomic<bool>& cancelled, const std::string& microphone = {}) {
    AudioContext audio_context;
    Capture buffer;
    ma_device device{};
    auto config = ma_device_config_init(ma_device_type_capture);
    config.capture.format = ma_format_f32;
    config.capture.channels = 1;
    config.sampleRate = rate;
    config.dataCallback = Capture::callback;
    config.pUserData = &buffer;
    if (!microphone.empty()) {
        const auto [devices, count] = audio_context.devices();
        for (ma_uint32 i = 0; i < count; ++i) {
            if (microphone == devices[i].name) {
                config.capture.pDeviceID = &devices[i].id;
                break;
            }
        }
    }
    if (ma_device_init(&audio_context.context, &config, &device) != MA_SUCCESS)
        throw std::runtime_error("microphone_unavailable");
    const auto release = [](ma_device* ptr) { ma_device_uninit(ptr); };
    const std::unique_ptr<ma_device, decltype(release)> guard(&device, release);
    if (ma_device_start(&device) != MA_SUCCESS) throw std::runtime_error("microphone_unavailable");

    whisper_vad_reset_state(vad);
    const auto start = Clock::now();
    auto last_frame = start;
    std::array<std::array<float, frame_size>, pre_roll_frames> pre_roll{};
    unsigned seen = 0;
    int silence = 0;
    std::vector<float> audio;
    const auto samples_max = static_cast<unsigned>(max_seconds * rate);
    audio.reserve(samples_max);
    while (!cancelled) {
        const auto now = Clock::now();
        if (buffer.overrun || now - last_frame >= 2s)
            throw std::runtime_error("microphone_unavailable");
        if (audio.empty() && now - start >= 8s) throw std::runtime_error("no_speech");
        if (now - start >= std::chrono::seconds(max_seconds))
            throw std::runtime_error(audio.empty() ? "no_speech" : "recording_too_long");

        std::array<float, frame_size> frame{};
        if (!buffer.next(frame)) {
            std::this_thread::sleep_for(5ms);
            continue;
        }
        last_frame = now;
        if (!whisper_vad_detect_speech_no_reset(vad, frame.data(), frame.size()))
            throw std::runtime_error("model_unavailable");
        const bool speech = whisper_vad_n_probs(vad) > 0 && whisper_vad_probs(vad)[0] >= 0.5f;
        if (audio.empty()) {
            pre_roll[seen++ % pre_roll_frames] = frame;
            if (!speech) continue;
            const auto first = seen > pre_roll_frames ? seen - pre_roll_frames : 0;
            for (auto i = first; i < seen; ++i) {
                const auto& prior = pre_roll[i % pre_roll_frames];
                audio.insert(audio.end(), prior.begin(), prior.end());
            }
        } else {
            if (audio.size() + frame.size() > samples_max)
                throw std::runtime_error("recording_too_long");
            audio.insert(audio.end(), frame.begin(), frame.end());
        }
        silence = speech ? 0 : silence + frame_size;
        if (silence >= silence_ms * (rate / 1000)) return audio;
    }
    return {};
}

bool read_line(std::string& line) {
    line.clear();
    bool oversized = false;
    for (int ch; (ch = std::cin.get()) != EOF;) {
        if (ch == '\n') {
            if (oversized) line.clear();
            return true;
        }
        if (line.size() < 16383) line.push_back(static_cast<char>(ch));
        else oversized = true;
    }
    return false;
}

class Worker {
public:
    Worker(const char* model, const char* vad_model) : model_path(model), vad_path(vad_model) {}

    bool load() {
        if (model && vad) return true;
        auto params = whisper_context_default_params();
        params.use_gpu = false;
        model.reset(whisper_init_from_file_with_params(model_path.c_str(), params));
        auto vad_params = whisper_vad_default_context_params();
        vad_params.use_gpu = false;
        vad.reset(whisper_vad_init_from_file_with_params(vad_path.c_str(), vad_params));
        return model && vad;
    }

    bool microphone_test() {
        if (!load()) return false;
        const std::atomic<bool> stop{false};
        return !capture(vad.get(), 800, 12, stop).empty();
    }

    void run() {
        std::string line;
        while (read_line(line)) {
            auto message = Json::parse(line, nullptr, false);
            if (!valid(message)) continue;
            const auto type = message["type"].get<std::string>();
            if (type == "shutdown") break;
            if (type == "record_stop" || type == "record_cancel") {
                if (active && message["session_id"] == active_session &&
                    message["payload"].value("record_request_id", Json()) == active_request)
                    cancelled = true;
                continue;
            }
            if (type != "configure" && type != "record_start") continue;
            if (active) {
                send(message, "error", {{"code", "busy"}}, false);
                continue;
            }
            if (job.joinable()) job.join();
            active_request = message["request_id"];
            active_session = message["session_id"];
            cancelled = false;
            active = true;
            job = std::thread([this, message, type] {
                try {
                    if (type == "configure") configure(message);
                    else record(message);
                } catch (const std::runtime_error& error) {
                    const std::string code(error.what());
                    if (code == "microphone_unavailable" || code == "no_speech" ||
                        code == "recording_too_long" || code == "model_unavailable")
                        send(message, "error", {{"code", code}});
                    else
                        send(message, "error", {{"code", "recognition_unavailable"}});
                } catch (...) {
                    send(message, "error", {{"code", "recognition_unavailable"}});
                }
            });
        }
        cancelled = true;
        if (job.joinable()) job.join();
    }

private:
    static bool valid(const Json& message) {
        if (!message.is_object() || message.size() != 5 || !message.contains("v") ||
            !message["v"].is_number_integer() || message["v"] != protocol ||
            !message.contains("payload") || !message["payload"].is_object()) return false;
        for (const auto* key : {"type", "request_id", "session_id"}) {
            if (!message.contains(key) || !message[key].is_string()) return false;
            const auto& value = message[key].get_ref<const std::string&>();
            if (value.empty() || value.size() > 128) return false;
        }
        return true;
    }

    void send(const Json& request, const char* type, const Json& payload, bool owns_job = true) {
        std::lock_guard<std::mutex> lock(output);
        if (owns_job && (std::string(type) != "status" || payload.value("state", "") == "model_ready"))
            active = false;
        std::cout << Json({{"v", protocol}, {"type", type}, {"request_id", request["request_id"]},
                          {"session_id", request["session_id"]}, {"payload", payload}}).dump()
                  << std::endl;
    }

    void configure(const Json& request) {
        const auto& settings = request["payload"];
        const auto requested_language = settings.at("language").get<std::string>();
        const auto requested_silence = settings.at("auto_stop_silence_ms").get<int>();
        const auto requested_maximum = settings.at("max_record_seconds").get<int>();
        if (whisper_lang_id(requested_language.c_str()) < 0 ||
            requested_silence < 20 || requested_silence > 3000 ||
            requested_maximum < 1 || requested_maximum > 60)
            throw std::invalid_argument("invalid_configuration");
        const auto started = Clock::now();
        send(request, "status", {{"state", "initializing"}});
        if (!load()) throw std::runtime_error("model_unavailable");
        microphone = settings.value("microphone", "");
        language = requested_language;
        silence_ms = requested_silence;
        max_seconds = requested_maximum;
        const auto elapsed = std::chrono::duration_cast<std::chrono::milliseconds>(Clock::now() - started);
        send(request, "status", {{"state", "model_ready"}, {"model_load_ms", elapsed.count()}});
    }

    void record(const Json& request) {
        if (!model || !vad || language.empty()) throw std::runtime_error("model_unavailable");
        send(request, "status", {{"state", "recording"}});
        const auto audio = capture(vad.get(), silence_ms, max_seconds, cancelled, microphone);
        if (cancelled) {
            send(request, "cancelled", Json::object());
            return;
        }
        send(request, "status", {{"state", "transcribing"}});
        auto params = whisper_full_default_params(WHISPER_SAMPLING_GREEDY);
        params.language = language.c_str();
        params.no_context = true;
        params.print_realtime = false;
        params.print_progress = false;
        params.print_timestamps = false;
        params.abort_callback = [](void* data) { return static_cast<std::atomic<bool>*>(data)->load(); };
        params.abort_callback_user_data = &cancelled;
        const auto started = Clock::now();
        const int result = whisper_full(model.get(), params, audio.data(), static_cast<int>(audio.size()));
        if (cancelled) {
            send(request, "cancelled", Json::object());
            return;
        }
        if (result != 0) throw std::runtime_error("recognition_unavailable");
        std::string transcript;
        for (int i = 0; i < whisper_full_n_segments(model.get()); ++i) {
            const std::string segment = whisper_full_get_segment_text(model.get(), i);
            if (segment.size() > 4096 - transcript.size()) break;
            transcript += segment;
        }
        const auto elapsed = std::chrono::duration_cast<std::chrono::milliseconds>(Clock::now() - started);
        send(request, "transcript", {{"text", transcript}, {"language", language},
                                    {"duration_ms", audio.size() / (rate / 1000)},
                                    {"transcription_ms", elapsed.count()}});
    }

    const std::string model_path;
    const std::string vad_path;
    std::unique_ptr<whisper_context, decltype(&whisper_free)> model{nullptr, whisper_free};
    std::unique_ptr<whisper_vad_context, decltype(&whisper_vad_free)> vad{nullptr, whisper_vad_free};
    std::string language;
    std::string microphone;
    int silence_ms = 800;
    int max_seconds = 12;
    std::mutex output;
    std::thread job;
    std::atomic<bool> active{false};
    std::atomic<bool> cancelled{false};
    Json active_request;
    Json active_session;
};
}

int main(int argc, char** argv) {
    whisper_log_set([](ggml_log_level, const char*, void*) {}, nullptr);
    const bool self_test = argc >= 2 && std::string(argv[1]) == "--self-test";
    if (self_test && argc == 2) {
        std::cout << "{\"build\":\"speech-worker-0.2.0\",\"protocol\":2}" << std::endl;
        return 0;
    }
    if (argc == 2 && std::string(argv[1]) == "--devices") {
        try {
            AudioContext audio;
            const auto [devices, count] = audio.devices();
            Json names = Json::array();
            for (ma_uint32 i = 0; i < count && i < 128; ++i)
                names.push_back(devices[i].name);
            std::cout << names.dump(-1, ' ', false, Json::error_handler_t::replace) << std::endl;
            return 0;
        } catch (...) {
            return 1;
        }
    }
    const bool microphone_test = argc == 4 && std::string(argv[1]) == "--microphone-test";
    if (argc != 4 || (!microphone_test && !self_test && std::string(argv[1]) != "--run"))
        return 2;
    Worker worker(argv[2], argv[3]);
    if (self_test) return worker.load() ? 0 : 1;
    if (microphone_test) {
        try {
            return worker.microphone_test() ? 0 : 1;
        } catch (...) {
            return 1;
        }
    }
    worker.run();
    return 0;
}
