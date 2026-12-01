#pragma once

#include <vector>

namespace pipeline {
enum class Pass { forward, backward };
enum class Phase { warmup, steady, drain };
struct Action {
    Pass pass;
    Phase phase;
    int microbatch;
};

// Stage A leads stage B by one forward. Stage B executes each F/B pair in order
// while stage A interleaves its next forward with its oldest backward.
inline std::vector<Action> schedule(int rank, int count, bool serialized)
{
    std::vector<Action> actions;
    if (rank == 1 || serialized || count == 1) {
        for (int i = 0; i < count; ++i) {
            actions.push_back({Pass::forward, Phase::steady, i});
            actions.push_back({Pass::backward, Phase::steady, i});
        }
        return actions;
    }
    actions.push_back({Pass::forward, Phase::warmup, 0});
    for (int i = 1; i < count; ++i) {
        actions.push_back({Pass::forward, Phase::steady, i});
        actions.push_back({Pass::backward, Phase::steady, i - 1});
    }
    actions.push_back({Pass::backward, Phase::drain, count - 1});
    return actions;
}
}
