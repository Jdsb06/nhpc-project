#pragma once

#include <array>
#include <atomic>
#include <cerrno>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

#include <pthread.h>
#include <sched.h>
#include <sys/utsname.h>
#include <time.h>

inline void require(bool condition, const char* message)
{
    if (!condition) {
        std::fprintf(stderr, "benchmark error: %s\n", message);
        std::abort();
    }
}

inline uint64_t now_ns()
{
    timespec value{};
#ifdef CLOCK_MONOTONIC_RAW
    constexpr clockid_t clock = CLOCK_MONOTONIC_RAW;
#else
    constexpr clockid_t clock = CLOCK_MONOTONIC;
#endif
    require(clock_gettime(clock, &value) == 0, "clock_gettime");
    return uint64_t(value.tv_sec) * 1000000000 + value.tv_nsec;
}

inline void pin_cpu(int cpu)
{
    cpu_set_t selected;
    CPU_ZERO(&selected);
    CPU_SET(cpu, &selected);
    require(pthread_setaffinity_np(pthread_self(), sizeof(selected), &selected) == 0,
            "could not set CPU affinity");
    require(sched_getcpu() == cpu, "thread is on the wrong CPU");
}

inline int number(const char* text, int min, int max)
{
    char* end = nullptr;
    errno = 0;
    const long value = std::strtol(text, &end, 10);
    require(errno == 0 && end != text && !*end && value >= min && value <= max,
            "invalid numeric argument");
    return int(value);
}

inline std::vector<int> placement()
{
    const char* value = std::getenv("NHPC_CPU_LIST");
    require(value && *value, "NHPC_CPU_LIST is required");
    std::vector<int> cpus;
    while (*value) {
        const std::string remaining(value);
        const auto comma = remaining.find(',');
        const int cpu = number(remaining.substr(0, comma).c_str(), 0, CPU_SETSIZE - 1);
        for (int previous : cpus)
            require(previous != cpu, "duplicate CPU selection");
        cpus.push_back(cpu);
        if (comma == std::string::npos)
            break;
        value += comma + 1;
    }
    return cpus;
}

inline void set_probe_payload(unsigned char* buffer, int length, uint64_t sequence)
{
    std::memcpy(buffer, &sequence, sizeof(sequence));
    for (int offset = sizeof(sequence); offset < length; ++offset)
        buffer[offset] = static_cast<unsigned char>(sequence + offset * 17);
}

template <class Channel>
void exchange_probe(Channel& probe, int rank, int length, int iterations,
                    uint64_t first_sequence, uint64_t* samples)
{
    alignas(64) unsigned char expected[256], received[256];
    for (int i = 0; i < iterations; ++i) {
        set_probe_payload(expected, length, first_sequence + i);
        if (rank == 0) {
            const uint64_t start = samples ? now_ns() : 0;
            probe.send(expected, length);
            probe.recv(received, length);
            if (samples)
                samples[i] = now_ns() - start;
            require(std::memcmp(expected, received, length) == 0, "incorrect reply payload");
        } else {
            probe.recv(received, length);
            require(std::memcmp(expected, received, length) == 0, "incorrect request payload");
            probe.send(received, length);
        }
    }
}

struct alignas(64) WorkerState {
    std::atomic<uint64_t> completions{0};
    std::atomic<bool> ready{false};
};

struct BulkState {
    std::atomic<bool> stop{false};
    std::mutex mutex;
    std::condition_variable idle;
};

inline unsigned char bulk_payload_byte(int lane, int offset)
{
    return static_cast<unsigned char>(lane * 29 + offset * 17);
}

template <class Channel>
void transfer_bulk(Channel& channel, int rank, int lane, int length,
                   BulkState& state, WorkerState& worker)
{
    std::vector<unsigned char> buffer(length);
    if (rank == 1) {
        for (int offset = sizeof(uint64_t); offset < length; ++offset)
            buffer[offset] = bulk_payload_byte(lane, offset);
    }
    channel.prepare(buffer.data(), length);
    worker.ready.store(true, std::memory_order_release);
    constexpr uint64_t terminal = uint64_t{1} << 63;
    constexpr int eager_window = 16;
    constexpr int tag_stride = 16;  // Lane IDs 0 through 8 occupy separate tags.
    const bool eager_size = length == 65536;
    uint64_t sequence = 1;
    for (;;) {
        const int slot = int((sequence - 1) % eager_window);
        const int offset = eager_size ? slot * tag_stride : 0;
        if (rank == 1) {
            const bool stop = state.stop.load(std::memory_order_acquire);
            const uint64_t header = sequence | (stop ? terminal : 0);
            std::memcpy(buffer.data(), &header, sizeof(header));
            channel.send(buffer.data(), length, offset);
            if (stop)
                break;
        } else {
            channel.recv(buffer.data(), length, offset);
            uint64_t header;
            std::memcpy(&header, buffer.data(), sizeof(header));
            if ((header & ~terminal) != sequence) {
                std::fprintf(stderr, "bulk lane=%d expected=%llu observed=%llu\n", lane,
                             static_cast<unsigned long long>(sequence),
                             static_cast<unsigned long long>(header & ~terminal));
                require(false, "incorrect bulk sequence");
            }
            if (sequence == 1 || (header & terminal)) {
                for (int offset = sizeof(header); offset < length; ++offset)
                    require(buffer[offset] == bulk_payload_byte(lane, offset), "incorrect bulk payload");
            } else {
                require(buffer.back() == bulk_payload_byte(lane, length - 1),
                        "incorrect bulk payload sentinel");
            }
            if (header & terminal)
                break;
            worker.completions.store(sequence, std::memory_order_relaxed);
        }
        // Eager send completion can precede delivery. Use distinct tags in
        // each 64 KiB window and reuse them only after the receiver drains it.
        if (eager_size && slot == eager_window - 1) {
            uint64_t ack = sequence;
            constexpr int ack_offset = eager_window * tag_stride;
            if (rank == 0) {
                channel.send(&ack, sizeof(ack), ack_offset);
            } else {
                ack = 0;
                channel.recv(&ack, sizeof(ack), ack_offset);
                require(ack == sequence, "incorrect bulk window acknowledgement");
            }
        }
        ++sequence;
    }
    channel.release();
}

template <class Transport>
int run_probe(int argc, char** argv)
{
    require(argc == 4 || argc == 8,
            "usage: latency PROBE_BYTES WARMUP SAMPLES [shared|dedicated none|idle|active WORKERS BULK_BYTES]");
    const int length = number(argv[1], 8, 256);
    require(length == 8 || length == 64 || length == 256, "unsupported probe size");
    const int warmup = number(argv[2], 1, 1000000);
    const int count = number(argv[3], 2, 1000000);
    const std::string layout = argc == 8 ? argv[4] : "shared";
    const std::string mode = argc == 8 ? argv[5] : "none";
    const int workers = argc == 8 ? number(argv[6], 0, 8) : 0;
    const int bulk_bytes = argc == 8 ? number(argv[7], 0, 1048576) : 0;
    const bool active = mode == "active";
    require(layout == "shared" || layout == "dedicated", "unknown resource layout");
    require((mode == "none" && workers == 0 && bulk_bytes == 0) ||
            (mode == "idle" && workers > 0 && bulk_bytes == 0) ||
            (active && workers > 0 && (bulk_bytes == 65536 || bulk_bytes == 1048576)),
            "inconsistent background mode, workers, or transfer size");
    const bool dedicated = layout == "dedicated";
    const auto cpus = placement();
    require(cpus.size() > size_t(workers), "not enough physical cores");
    pin_cpu(cpus.front());

    Transport transport(dedicated, workers);
    const int rank = transport.rank();
    auto probe = transport.channel(0);
    std::vector<uint64_t> samples(count);
    utsname node{};
    require(uname(&node) == 0, "cannot read node name");
    std::fprintf(stderr, "PROBE rank=%d host=%s cpu=%d\n", rank, node.nodename, cpus.front());
    transport.verify();
    transport.barrier();

    BulkState bulk;
    std::array<WorkerState, 8> worker_states;
    std::vector<std::thread> threads;
    for (int i = 0; i < workers; ++i) {
        threads.emplace_back([&, i] {
            pin_cpu(cpus[i + 1]);
            auto channel = transport.channel(i + 1);
            std::fprintf(stderr, "WORKER rank=%d lane=%d cpu=%d\n", rank, i + 1, cpus[i + 1]);
            if (active) {
                transfer_bulk(channel, rank, i + 1, bulk_bytes, bulk, worker_states[i]);
            } else {
                std::unique_lock<std::mutex> lock(bulk.mutex);
                worker_states[i].ready.store(true, std::memory_order_release);
                bulk.idle.wait(lock, [&] { return bulk.stop.load(std::memory_order_acquire); });
            }
        });
    }

    const uint64_t ready_deadline = now_ns() + 15000000000ULL;
    for (int i = 0; i < workers; ++i) {
        while (!worker_states[i].ready.load(std::memory_order_acquire) ||
               (active && rank == 0 && worker_states[i].completions.load(std::memory_order_relaxed) < 2)) {
            require(now_ns() < ready_deadline, "background priming timed out");
            std::this_thread::sleep_for(std::chrono::microseconds(50));
        }
    }
    transport.barrier();
    exchange_probe(probe, rank, length, warmup, 1, nullptr);

    const auto snapshot = [&] {
        std::array<uint64_t, 8> values{};
        for (int i = 0; i < workers; ++i)
            values[i] = worker_states[i].completions.load(std::memory_order_relaxed);
        return values;
    };
    const int first_half = count / 2;
    const uint64_t start = now_ns();
    const auto before = snapshot();
    exchange_probe(probe, rank, length, first_half, warmup + 1, samples.data());
    const auto middle = snapshot();
    exchange_probe(probe, rank, length, count - first_half, warmup + first_half + 1,
                   samples.data() + first_half);
    const auto after = snapshot();
    const uint64_t elapsed = now_ns() - start;

    uint64_t stop = 0x51a4e0f7;
    if (rank == 0) {
        probe.send(&stop, sizeof(stop));
    } else {
        stop = 0;
        probe.recv(&stop, sizeof(stop));
        require(stop == 0x51a4e0f7, "incorrect stop message");
    }
    {
        std::lock_guard<std::mutex> lock(bulk.mutex);
        bulk.stop.store(true, std::memory_order_release);
    }
    bulk.idle.notify_all();
    for (auto& thread : threads)
        thread.join();
    transport.barrier();

    if (rank == 0) {
        uint64_t delivered = 0;
        for (int i = 0; i < workers; ++i) {
            if (active)
                require(before[i] >= 2 && middle[i] > before[i] && after[i] > middle[i],
                        "worker did not complete transfers in both halves of the probe window");
            std::fprintf(stderr, "OVERLAP lane=%d before=%llu middle=%llu after=%llu drained=%llu\n",
                         i + 1, static_cast<unsigned long long>(before[i]),
                         static_cast<unsigned long long>(middle[i]),
                         static_cast<unsigned long long>(after[i]),
                         static_cast<unsigned long long>(worker_states[i].completions.load()));
            delivered += after[i] - before[i];
        }
        std::fprintf(stderr, "WINDOW elapsed_ns=%llu bulk_delivered=%llu bulk_bytes=%llu\n",
                     static_cast<unsigned long long>(elapsed),
                     static_cast<unsigned long long>(delivered),
                     static_cast<unsigned long long>(delivered * bulk_bytes));
        std::puts("sample,rtt_ns");
        for (size_t i = 0; i < samples.size(); ++i)
            std::printf("%zu,%llu\n", i, static_cast<unsigned long long>(samples[i]));
        require(std::fflush(stdout) == 0 && !std::ferror(stdout), "cannot write samples");
    }
    return 0;
}
