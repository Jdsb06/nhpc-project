#pragma once

#include "transport.hpp"
#include <functional>
#include <utility>

namespace pipeline {
// Optional third core. Passive controls sleep. The active CPU control runs a
// repeatable cache-local integer workload on the same core until training ends.
class BackgroundWorker {
    Background options_;
    int cpu_, rank_;
    std::function<void(int)> transfer_;
    std::mutex mutex_;
    std::condition_variable condition_;
    int generation_ = 0, finished_ = 0;
    std::atomic<bool> training_done_{false};
    bool closing_ = false;
    uint64_t active_ns_ = 0, iterations_ = 0;
    std::atomic<uint64_t> sink_{0};
    std::thread worker_;

    void run()
    {
        pin_cpu(cpu_);
        std::fprintf(stderr, "THREAD rank=%d role=background cpu=%d\n", rank_, sched_getcpu());
        uint64_t scratch[4096]{};
        for (;;) {
            std::unique_lock<std::mutex> lock(mutex_);
            condition_.wait(lock, [&] { return closing_ || finished_ != generation_; });
            if (closing_)
                return;
            const int generation = generation_;
            lock.unlock();
            const auto begin = now_ns();
            uint64_t iterations = 0;
            if (options_.transfers()) {
                transfer_(generation - 1);
            } else if (options_.activity == Background::cpu) {
                uint64_t state = generation;
                while (!training_done_.load(std::memory_order_acquire)) {
                    for (int i = 0; i < 256; ++i) {
                        state = state * 6364136223846793005ULL + scratch[state % 4096] + 1;
                        scratch[state % 4096] = state;
                    }
                    iterations += 256;
                }
                // Publishing the final state keeps the generated work observable.
                sink_.store(state, std::memory_order_relaxed);
            }
            lock.lock();
            active_ns_ = (options_.transfers() || options_.activity == Background::cpu) ? now_ns() - begin : 0;
            iterations_ = iterations;
            finished_ = generation;
            condition_.notify_one();
        }
    }

public:
    BackgroundWorker(Background options, int cpu, int rank, std::function<void(int)> transfer)
        : options_(options), cpu_(cpu), rank_(rank), transfer_(std::move(transfer)),
          worker_(&BackgroundWorker::run, this) {}

    ~BackgroundWorker()
    {
        {
            std::lock_guard<std::mutex> lock(mutex_);
            closing_ = true;
            condition_.notify_one();
        }
        worker_.join();
    }
    void start(int step)
    {
        std::lock_guard<std::mutex> lock(mutex_);
        training_done_.store(false, std::memory_order_relaxed);
        generation_ = step + 1;
        condition_.notify_one();
    }
    void finish_training()
    {
        training_done_.store(true, std::memory_order_release);
    }
    void finish_step(int step)
    {
        std::unique_lock<std::mutex> lock(mutex_);
        condition_.wait(lock, [&] { return finished_ == step + 1; });
    }
    uint64_t active_ns() const { return active_ns_; }
    uint64_t iterations() const { return iterations_; }
};
}
