#include "../src/model.hpp"
#include <cassert>

using namespace pipeline;

double loss(Reference& ref)
{
    ref.a.forward(ref.x.data(), ref.h.data(), 4);
    ref.boundary.forward(ref.h.data(), ref.activation.data(), 4);
    ref.b.forward(ref.activation.data(), ref.y.data(), 4);
    return loss_gradient(ref.y.data(), ref.dy.data(), ref.y.size(), 0, ref.y.size());
}

int main()
{
    Layer<double> known(2, 2, true, 0);
    known.weights = {1, 2, -1, -2};
    known.biases = {0.5, -0.5};
    const double x[] = {1, 2, 3, 0};
    const double dy[] = {4, 2, 1, 0.5};
    double y[4], dx[4];
    known.forward(x, y, 2);
    known.backward(x, y, dy, dx, 2);
    assert(y[0] == 0 && y[1] == 0 && y[2] == 3.5 && y[3] == 5.5);
    assert(dx[0] == 0 && dx[1] == 0 && dx[2] == 2 && dx[3] == -2);
    assert(known.dw == std::vector<double>({3, 1.5, 0, 0}));
    assert(known.db == std::vector<double>({1, 0.5}));

    Reference ref({3, 4, 5, 2, 2}, 2);
    ref.compute(0);
    for (auto* layer : {&ref.a, &ref.boundary, &ref.b}) {
        for (bool bias : {false, true}) {
            auto& params = bias ? layer->biases : layer->weights;
            const auto& gradients = bias ? layer->db : layer->dw;
            for (size_t i = 0; i < params.size(); ++i) {
                constexpr double epsilon = 1e-6;
                const double value = params[i];
                params[i] = value + epsilon;
                const double plus = loss(ref);
                params[i] = value - epsilon;
                const double minus = loss(ref);
                params[i] = value;
                assert(std::abs((plus - minus) / (2 * epsilon) - gradients[i]) < 1e-8);
            }
        }
    }
    const auto weight = ref.a.weights.front(), gradient = ref.a.dw.front();
    ref.update();
    assert(ref.a.weights.front() == weight - 0.025 * gradient);
    assert(ref.a.dw.front() == 0);
}
