#pragma once

#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <stdexcept>
#include <string>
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
void exchange_probe(Channel& probe, int rank, int length, int warmup,
                    std::vector<uint64_t>& samples)
{
    alignas(64) unsigned char expected[256], received[256];
    for (int i = 0; i < warmup + int(samples.size()); ++i) {
        set_probe_payload(expected, length, uint64_t(i) + 1);
        if (rank == 0) {
            const bool measured = i >= warmup;
            const uint64_t start = measured ? now_ns() : 0;
            probe.send(expected, length);
            probe.recv(received, length);
            if (measured)
                samples[i - warmup] = now_ns() - start;
            require(std::memcmp(expected, received, length) == 0, "incorrect reply payload");
        } else {
            probe.recv(received, length);
            require(std::memcmp(expected, received, length) == 0, "incorrect request payload");
            probe.send(received, length);
        }
    }
}

template <class Transport>
int run_probe(int argc, char** argv)
{
    require(argc == 4, "usage: latency PROBE_BYTES WARMUP SAMPLES");
    const int length = number(argv[1], 8, 256);
    require(length == 8 || length == 64 || length == 256, "unsupported probe size");
    const int warmup = number(argv[2], 1, 1000000);
    const int count = number(argv[3], 1, 1000000);
    const int cpu = placement().front();
    pin_cpu(cpu);
    Transport transport;
    const int rank = transport.rank();
    auto probe = transport.channel(0);
    std::vector<uint64_t> samples(count);
    utsname node{};
    require(uname(&node) == 0, "cannot read node name");
    std::fprintf(stderr, "rank=%d host=%s probe_cpu=%d\n", rank, node.nodename, cpu);
    transport.barrier();
    exchange_probe(probe, rank, length, warmup, samples);
    transport.barrier();
    if (rank == 0) {
        std::puts("sample,rtt_ns");
        for (size_t i = 0; i < samples.size(); ++i)
            std::printf("%zu,%llu\n", i, static_cast<unsigned long long>(samples[i]));
        require(std::fflush(stdout) == 0 && !std::ferror(stdout), "cannot write samples");
    }
    return 0;
}
