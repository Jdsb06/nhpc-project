#include "background.hpp"
#include "model.hpp"
#include "schedule.hpp"

#include <fstream>
#include <iomanip>
#include <immintrin.h>

namespace pipeline {
struct Options {
    bool dedicated, mlp, serialized, validate;
    int microbatches, warmup, steps;
    std::array<int, 2> bytes;
    std::array<int, 4> compute;
    Shape shape{};
    Background background{};
    std::string kind, output;
};

Options options(int argc, char** argv)
{
    require(argc == 16 || argc == 21, "usage: binary out shared|dedicated synth|mlp|unidir|bidir 1f1b|serial "
                        "microbatches warmup steps validate tensorA tensorG fA bA fB bB "
                        "input,hidden,boundary,output,samples [background-mode sender isolate messages bytes]");
    Options opt{};
    opt.output = argv[1];
    const std::string layout = argv[2], schedule_name = argv[4];
    opt.kind = argv[3];
    require(layout == "dedicated" || layout == "shared", "unknown layout");
    require(opt.kind == "synth" || opt.kind == "mlp" || opt.kind == "unidir" || opt.kind == "bidir",
            "unknown workload");
    require(schedule_name == "serial" || schedule_name == "1f1b", "unknown schedule");
    opt.dedicated = layout == "dedicated";
    opt.mlp = opt.kind == "mlp";
    opt.serialized = schedule_name == "serial";
    opt.microbatches = number(argv[5], 1, 32);
    opt.warmup = number(argv[6], 0, 10000);
    opt.steps = number(argv[7], 1, 10000);
    opt.validate = number(argv[8], 0, 1);
    for (int stream = 0; stream < 2; ++stream) {
        opt.bytes[stream] = number(argv[9 + stream], 8, 16 * 1024 * 1024);
        require(opt.bytes[stream] % sizeof(float) == 0, "tensor byte length must be a multiple of four");
    }
    for (int op = 0; op < 4; ++op)
        opt.compute[op] = number(argv[11 + op], 0, 100000);
    if (opt.mlp) {
        std::vector<int> values;
        std::string shape = argv[15];
        size_t begin = 0;
        for (int field = 0; field < 5; ++field) {
            const auto end = shape.find(',', begin);
            require((end == std::string::npos) == (field == 4), "invalid MLP shape");
            values.push_back(number(shape.substr(begin, end - begin).c_str(), 1, 4096));
            begin = end + 1;
        }
        opt.shape = {values[0], values[1], values[2], values[3], values[4]};
        const int bytes = opt.shape.boundary * opt.shape.samples * int(sizeof(float));
        require(bytes >= 8 && opt.bytes[0] == bytes && opt.bytes[1] == bytes,
                "MLP tensor lengths must match the model boundary");
        require(std::all_of(opt.compute.begin(), opt.compute.end(), [](int x) { return x == 0; }),
                "MLP compute durations must be zero");
    }
    if (argc == 21) {
        const std::string activity = argv[16];
        const std::vector<std::string> names{"disabled", "none", "idle", "cpu", "bulk"};
        const auto match = std::find(names.begin() + 1, names.end(), activity);
        require(match != names.end(), "unknown background activity");
        opt.background.activity = static_cast<Background::Activity>(match - names.begin());
        opt.background.source = number(argv[17], 0, 1);
        opt.background.isolated = number(argv[18], 0, 1);
        opt.background.messages = number(argv[19], 1, 16);
        opt.background.bytes = number(argv[20], 8, 4 * 1024 * 1024);
        require(opt.background.bytes % sizeof(float) == 0 && (!opt.background.isolated || opt.background.transfers()),
                "invalid background buffer or isolation");
        require(opt.kind == "synth", "background suite uses the synthetic pipeline");
    }
    require((uint64_t(opt.bytes[0]) + opt.bytes[1]) * opt.microbatches <= 256 * 1024 * 1024,
            "pipeline tensor storage exceeds 256 MiB per rank");
    return opt;
}

struct Timing {
    uint64_t begin = 0, start = 0, end = 0;
};
struct Event {
    Timing timing;
    unsigned retries;
};
struct Step {
    uint64_t elapsed, compute, sync, update, progress, polls;
    double loss;
    uint64_t training, background_active, background_iterations;
};

class Pump {
    Transport& transport_;
    std::array<std::unique_ptr<Transfer[]>, streams>& tasks_;
    std::array<int, streams> counts_;
    int cpu_;
    std::atomic<int> epoch_{0}, done_{0}, pipeline_done_{0};
    uint64_t progress_ns_ = 0, cycles_ = 0;
    std::thread worker_;

    void run()
    {
        pin_cpu(cpu_);
        std::fprintf(stderr, "THREAD rank=%d role=progress cpu=%d\n", transport_.rank(), sched_getcpu());
        for (int previous = 0;; ++previous) {
            int epoch;
            while ((epoch = epoch_.load(std::memory_order_acquire)) == previous)
                _mm_pause();
            if (epoch < 0)
                return;
            progress_ns_ = cycles_ = 0;
            std::array<int, streams> next{};
            bool pipeline_signaled = false;
            while (next != counts_) {
                const auto begin = now_ns();
                bool work = false;
                for (int stream = 0; stream < streams; ++stream) {
                    if (next[stream] == counts_[stream])
                        continue;
                    auto& task = tasks_[stream][next[stream]];
                    const auto state = task.state.load(std::memory_order_acquire);
                    if (state == Transfer::ready) {
                        work = true;
                        const auto post = now_ns();
                        if (transport_.post(task)) {
                            task.post_ns = post;
                            task.state.store(Transfer::posted, std::memory_order_relaxed);
                        } else {
                            ++task.retries;
                        }
                    }
                    if (task.state.load(std::memory_order_relaxed) == Transfer::posted) {
                        work = true;
                        if (transport_.poll(task)) {
                            task.end_ns = now_ns();
                            task.state.store(Transfer::complete, std::memory_order_release);
                            ++next[stream];
                        }
                    }
                }
                if (!pipeline_signaled && next[0] == counts_[0] && next[1] == counts_[1]) {
                    pipeline_done_.store(epoch, std::memory_order_release);
                    pipeline_signaled = true;
                }
                if (work) {
                    transport_.progress();
                    progress_ns_ += now_ns() - begin;
                    ++cycles_;
                } else {
                    _mm_pause();
                }
            }
            done_.store(epoch, std::memory_order_release);
        }
    }

public:
    Pump(Transport& transport, std::array<std::unique_ptr<Transfer[]>, streams>& tasks,
         std::array<int, streams> counts, int cpu)
        : transport_(transport), tasks_(tasks), counts_(counts), cpu_(cpu), worker_(&Pump::run, this) {}
    ~Pump()
    {
        epoch_.store(-1, std::memory_order_release);
        worker_.join();
    }
    void start(int step) { epoch_.store(step + 1, std::memory_order_release); }
    void finish(int step)
    {
        while (done_.load(std::memory_order_acquire) != step + 1)
            _mm_pause();
    }
    void finish_pipeline(int step)
    {
        while (pipeline_done_.load(std::memory_order_acquire) != step + 1)
            _mm_pause();
    }
    uint64_t progress_ns() const { return progress_ns_; }
    uint64_t cycles() const { return cycles_; }
};

void wait(const Transfer& task)
{
    while (task.state.load(std::memory_order_acquire) != Transfer::complete)
        _mm_pause();
}

void busy(int us)
{
    if (us == 0)
        return;
    const auto deadline = now_ns() + uint64_t(us) * 1000;
    while (now_ns() < deadline)
        _mm_pause();
}

const char* phase(Phase item)
{
    if (item == Phase::warmup)
        return "warmup";
    if (item == Phase::drain)
        return "drain";
    return "steady";
}

void run(const Options& opt, Transport& net, const std::vector<int>& cpus)
{
    const int rank = net.rank(), count = opt.microbatches;
    const bool diagnostic = opt.kind == "unidir" || opt.kind == "bidir";
    const auto bg = opt.background;
    const std::array<int, streams> counts{count, opt.kind == "unidir" ? 0 : count,
                                         bg.transfers() ? bg.messages : 0};
    const std::array<int, streams> bytes{opt.bytes[0], opt.bytes[1], bg.bytes};
    std::array<std::unique_ptr<Transfer[]>, streams> tasks;
    std::array<std::vector<float>, streams> slabs;
    const auto actions = schedule(rank, count, opt.serialized);
    std::vector<Timing> action_timings(actions.size());
    std::unique_ptr<Stage> model;
    if (opt.mlp)
        model = std::make_unique<Stage>(rank, opt.shape, count, opt.validate);
    for (int stream = 0; stream < 2 + int(bg.enabled()); ++stream) {
        auto& slab = slabs[stream];
        const int sender = stream == 2 ? bg.source : stream;
        const int slots = stream == 2 ? (bg.activity == Background::none ? 0 : bg.messages) : count;
        slab.resize(size_t(slots) * bytes[stream] / sizeof(float));
        if (!model && !slab.empty() && rank == sender)
            std::memset(slab.data(), 0x57 + stream, slab.size() * sizeof(float));
        if (!slab.empty())
            net.prepare(stream, slab.data(), slab.size() * sizeof(float), bytes[stream]);
        tasks[stream] = std::make_unique<Transfer[]>(counts[stream]);
        for (int mb = 0; mb < counts[stream]; ++mb) {
            auto& task = tasks[stream][mb];
            task.buffer = slab.data() + mb * (bytes[stream] / sizeof(float));
            task.bytes = bytes[stream];
            task.stream = stream;
            task.tag = 64 * stream + mb;
            task.receive = rank != sender;
        }
        std::fprintf(stderr, "RESOURCE rank=%d stream=%d id=%d\n", rank, stream, net.resource(stream));
    }

    const auto seq = [](int stream, int step, int mb) {
        return (uint64_t(0x398a42 + stream) << 32) | (uint64_t(step) * 32 + mb);
    };
    const auto ready = [&](int stream, int mb, int step) {
        auto& task = tasks[stream][mb];
        require(task.state.load(std::memory_order_relaxed) == Transfer::empty, "duplicate tensor post");
        if (!model && !task.receive) {
            const uint64_t sequence = seq(stream, step, mb);
            std::memcpy(task.buffer, &sequence, sizeof(sequence));
        }
        task.ready_ns = now_ns();
        task.state.store(Transfer::ready, std::memory_order_release);
    };
    const auto consume = [&](int stream, int mb, int step) {
        const auto& task = tasks[stream][mb];
        wait(task);
        if (!model) {
            uint64_t received;
            std::memcpy(&received, task.buffer, sizeof(received));
            require(received == seq(stream, step, mb), "tensor sequence mismatch");
            auto* bytes = static_cast<const unsigned char*>(task.buffer);
            require(task.bytes == 8 || bytes[task.bytes - 1] == 0x57 + stream, "tensor sentinel mismatch");
            if (opt.validate)
                for (int i = 8; i < task.bytes; ++i)
                    require(bytes[i] == 0x57 + stream, "tensor payload mismatch");
        }
    };

    const std::string prefix = opt.output + "/rank" + std::to_string(rank);
    std::ofstream steps(prefix + "-steps.csv"), events(prefix + "-events.csv");
    require(steps && events, "cannot open output");
    steps << "step,elapsed,compute,sync,update,progress,polls,loss,training,background_active,background_iterations\n"
          << std::setprecision(10);
    events << "step,kind,phase,mb,stream,ready,start,end,retries\n";
    const size_t communications = counts[0] + counts[1] + counts[2];
    const size_t per_step = communications + (diagnostic ? 0 : actions.size());
    std::vector<Step> step_records(opt.steps);
    std::vector<Event> event_records(size_t(opt.steps) * per_step);
    {
        Pump pump(net, tasks, counts, cpus[1]);
        std::unique_ptr<BackgroundWorker> worker;
        if (bg.enabled()) {
            worker = std::make_unique<BackgroundWorker>(bg, cpus[2], rank, [&](int step) {
                for (int mb = 0; mb < counts[2]; ++mb)
                    ready(2, mb, step);
                for (int mb = 0; mb < counts[2]; ++mb) {
                    if (tasks[2][mb].receive)
                        consume(2, mb, step);
                    else
                        wait(tasks[2][mb]);
                }
            });
        }
        net.barrier();
        for (int step = 0; step < opt.warmup + opt.steps; ++step) {
            for (int stream = 0; stream < streams; ++stream)
                for (int mb = 0; mb < counts[stream]; ++mb) {
                    auto& task = tasks[stream][mb];
                    task.state.store(Transfer::empty, std::memory_order_relaxed);
                    task.retries = 0;
                }
            if (model)
                model->begin(step);
            const uint64_t begin = now_ns();
            pump.start(step);
            if (worker)
                worker->start(step);
            uint64_t compute = 0;
            if (diagnostic) {
                for (int mb = 0; mb < count; ++mb) {
                    for (int stream = 0; stream < 2; ++stream)
                        if (mb < counts[stream])
                            ready(stream, mb, step);
                    for (int stream = 0; stream < 2; ++stream)
                        if (mb < counts[stream] && tasks[stream][mb].receive)
                            consume(stream, mb, step);
                    for (int stream = 0; stream < 2; ++stream)
                        if (mb < counts[stream] && !tasks[stream][mb].receive)
                            wait(tasks[stream][mb]);
                }
            } else {
                if (rank == 1)
                    ready(0, 0, step);
                for (size_t op = 0; op < actions.size(); ++op) {
                    const auto& action = actions[op];
                    const int mb = action.microbatch;
                    const bool forward = action.pass == Pass::forward;
                    auto& timing = action_timings[op];
                    auto* activation = static_cast<float*>(tasks[0][mb].buffer);
                    auto* gradient = static_cast<float*>(tasks[1][mb].buffer);
                    timing.begin = now_ns();
                    if (rank == 0 && forward)
                        ready(1, mb, step);
                    if (rank == 1 && forward)
                        consume(0, mb, step);
                    if (rank == 0 && !forward)
                        consume(1, mb, step);
                    if (rank == 1 && forward && !opt.serialized && mb + 1 < count)
                        ready(0, mb + 1, step);
                    timing.start = now_ns();
                    if (!model)
                        busy(opt.compute[2 * rank + !forward]);
                    else if (forward)
                        model->forward(step, mb, activation);
                    else
                        model->backward(step, mb, activation, gradient);
                    timing.end = now_ns();
                    compute += timing.end - timing.start;
                    if (rank == 0 && forward)
                        ready(0, mb, step);
                    if (rank == 1 && !forward) {
                        ready(1, mb, step);
                        if (opt.serialized && mb + 1 < count) {
                            wait(tasks[1][mb]);
                            ready(0, mb + 1, step);
                        }
                    }
                }
            }
            if (worker)
                pump.finish_pipeline(step);
            else
                pump.finish(step);
            const uint64_t update = now_ns();
            if (model)
                model->finish();
            const uint64_t training = now_ns();
            if (worker) {
                worker->finish_training();
                worker->finish_step(step);
                pump.finish(step);
            }
            const uint64_t sync = now_ns();
            net.barrier();
            const uint64_t end = now_ns();

            if (step < opt.warmup)
                continue;
            const int measured = step - opt.warmup;
            step_records[measured] = {end - begin, compute, end - sync, training - update,
                pump.progress_ns(), pump.cycles(), model ? model->loss : 0, training - begin,
                worker ? worker->active_ns() : 0, worker ? worker->iterations() : 0};
            auto* event = event_records.data() + measured * per_step;
            for (int stream = 0; stream < streams; ++stream)
                for (int mb = 0; mb < counts[stream]; ++mb) {
                    const auto& task = tasks[stream][mb];
                    *event++ = {{task.ready_ns - begin, task.post_ns - begin, task.end_ns - begin},
                                task.retries};
                }
            if (!diagnostic)
                for (const auto& timing : action_timings)
                    *event++ = {{timing.begin - begin, timing.start - begin, timing.end - begin}, 0};
        }
    }
    net.release();
    for (int measured = 0; measured < opt.steps; ++measured) {
        const auto& step = step_records[measured];
        steps << measured << ',' << step.elapsed << ',' << step.compute << ',' << step.sync
              << ',' << step.update << ',' << step.progress << ',' << step.polls << ',' << step.loss
              << ',' << step.training << ',' << step.background_active << ',' << step.background_iterations << '\n';
        const auto* event = event_records.data() + measured * per_step;
        const auto write_timing = [&events](const Event& value) {
            events << value.timing.begin << ',' << value.timing.start << ',' << value.timing.end
                   << ',' << value.retries << '\n';
        };
        for (int stream = 0; stream < streams; ++stream)
            for (int mb = 0; mb < counts[stream]; ++mb) {
                events << measured << ',' << (tasks[stream][mb].receive ? "recv" : "send") << ",-," << mb
                       << ',' << stream << ',';
                write_timing(*event++);
            }
        if (!diagnostic)
            for (const auto& action : actions) {
                events << measured << ',' << (action.pass == Pass::forward ? "F" : "B") << ','
                       << phase(action.phase) << ',' << action.microbatch << ",-,";
                write_timing(*event++);
            }
    }
    steps.close();
    events.close();
    require(steps && events, "cannot write results");
    const Error error = model ? model->error : Error{};
    std::fprintf(stderr,
        "VALIDATED rank=%d checked=%d output=%.9g loss=%.9g activation_gradient=%.9g "
        "parameter_gradient=%.9g parameter=%.9g\n",
        rank, int(opt.validate), error.output, error.loss, error.activation_gradient,
        error.parameter_gradient, error.parameter);
}
}

int main(int argc, char** argv)
{
    const auto opt = pipeline::options(argc, argv);
    const auto cpus = placement();
    require(cpus.size() >= size_t(2 + int(opt.background.enabled())), "insufficient distinct allowed CPUs");
    pin_cpu(cpus[0]);
    auto net = pipeline::connect(opt.dedicated, opt.background);
    std::fprintf(stderr, "THREAD rank=%d role=stage cpu=%d\n", net->rank(), sched_getcpu());
    pipeline::run(opt, *net, cpus);
}
