#pragma once

#include "../../src/benchmark.hpp"
#include <memory>

namespace pipeline {
constexpr int streams = 3;

struct Background {
    enum Activity { disabled, none, idle, cpu, bulk };
    Activity activity = disabled;
    int source = 0, messages = 0, bytes = 0;
    bool isolated = false;

    bool enabled() const { return activity != disabled; }
    bool transfers() const { return activity == bulk; }
};

struct Transfer {
    enum State { empty, ready, posted, complete };
    std::atomic<State> state{empty};
    void* buffer = nullptr;
    int bytes = 0;
    int stream = 0; // 0 activation, 1 gradient, 2 background
    int tag = 0;
    bool receive = false;
    uint64_t ready_ns = 0, post_ns = 0, end_ns = 0;
    unsigned retries = 0;
};

class Transport {
public:
    virtual ~Transport() = default;
    virtual int rank() const = 0;
    virtual int resource(int stream) const = 0;
    virtual void barrier() = 0;
    virtual void prepare(int stream, void* base, size_t bytes, int message_bytes) = 0;
    virtual void release() {}
    virtual bool post(Transfer& task) = 0;
    virtual bool poll(Transfer& task) = 0;
    virtual void progress() = 0;
};

std::unique_ptr<Transport> connect(bool dedicated, const Background& background);
}
