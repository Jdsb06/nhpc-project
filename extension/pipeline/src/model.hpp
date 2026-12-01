#pragma once

#include "transport.hpp"
#include <algorithm>
#include <cmath>

namespace pipeline {
struct Shape {
    int input, hidden, boundary, output, samples;
};
struct Error {
    double output = 0, loss = 0, activation_gradient = 0, parameter_gradient = 0, parameter = 0;

    static void compare(double& maximum, double actual, double expected)
    {
        require(std::isfinite(actual) && std::isfinite(expected), "non-finite training value");
        const double difference = std::abs(actual - expected);
        maximum = std::max(maximum, difference);
        require(difference <= 2e-5 + 2e-4 * std::abs(expected), "distributed MLP differs from reference");
    }
};

inline float fixture(uint64_t index)
{
    index += 0x9e3779b97f4a7c15ULL;
    index = (index ^ (index >> 30)) * 0xbf58476d1ce4e5b9ULL;
    index = (index ^ (index >> 27)) * 0x94d049bb133111ebULL;
    return float(int((index ^ (index >> 31)) % 2049) - 1024) / 1024;
}

template <class Real>
struct Layer {
    int in, out;
    bool relu;
    std::vector<Real> weights, biases, dw, db;

    Layer(int inputs, int outputs, bool relu_enabled, uint64_t seed)
        : in(inputs), out(outputs), relu(relu_enabled), weights(size_t(inputs) * outputs),
          biases(outputs), dw(weights.size()), db(biases.size())
    {
        const Real scale = Real(1) / std::sqrt(double(in));
        for (size_t i = 0; i < weights.size(); ++i)
            weights[i] = fixture(seed + i) * scale;
        for (size_t i = 0; i < biases.size(); ++i)
            biases[i] = fixture(seed + weights.size() + i) * Real(0.1);
    }

    void forward(const Real* x, Real* y, int rows) const
    {
        for (int row = 0; row < rows; ++row) {
            std::copy(biases.begin(), biases.end(), y);
            for (int i = 0; i < in; ++i)
                for (int j = 0; j < out; ++j)
                    y[j] += x[i] * weights[size_t(i) * out + j];
            if (relu)
                for (int j = 0; j < out; ++j)
                    y[j] = std::max(Real(0), y[j]);
            x += in;
            y += out;
        }
    }

    void backward(const Real* x, const Real* y, const Real* dy, Real* dx, int rows)
    {
        for (int row = 0; row < rows; ++row) {
            const auto gradient = [&](int j) { return relu && y[j] <= 0 ? Real(0) : dy[j]; };
            for (int j = 0; j < out; ++j)
                db[j] += gradient(j);
            for (int i = 0; i < in; ++i) {
                Real sum = 0;
                for (int j = 0; j < out; ++j) {
                    const size_t k = size_t(i) * out + j;
                    const Real value = gradient(j);
                    dw[k] += x[i] * value;
                    sum += weights[k] * value;
                }
                if (dx)
                    dx[i] = sum;
            }
            x += in;
            y += out;
            dy += out;
            if (dx)
                dx += in;
        }
    }

    void update()
    {
        for (size_t i = 0; i < weights.size(); ++i)
            weights[i] -= Real(0.025) * dw[i];
        for (size_t i = 0; i < biases.size(); ++i)
            biases[i] -= Real(0.025) * db[i];
        std::fill(dw.begin(), dw.end(), Real(0));
        std::fill(db.begin(), db.end(), Real(0));
    }
};

template <class Real>
void inputs(Real* x, size_t count, uint64_t first)
{
    for (size_t i = 0; i < count; ++i)
        x[i] = fixture(0x400000000ULL + first + i);
}

template <class Real>
double loss_gradient(const Real* y, Real* dy, size_t count, uint64_t first, size_t normalizer)
{
    double loss = 0;
    for (size_t i = 0; i < count; ++i) {
        const Real error = y[i] - (fixture(0x600000000ULL + first + i) * Real(0.5));
        dy[i] = error * (Real(2) / normalizer);
        loss += double(error) * error / normalizer;
    }
    return loss;
}

class Reference {
    Shape shape_;
    int rows_;

public:
    Layer<double> a, boundary, b;
    std::vector<double> x, h, activation, y, dy, gradient, dh;
    double loss = 0;

    Reference(Shape shape, int microbatches)
        : shape_(shape), rows_(shape.samples * microbatches),
          a(shape.input, shape.hidden, true, 11),
          boundary(shape.hidden, shape.boundary, true, 0x1000000),
          b(shape.boundary, shape.output, false, 0x2000000),
          x(size_t(rows_) * shape.input), h(size_t(rows_) * shape.hidden),
          activation(size_t(rows_) * shape.boundary), y(size_t(rows_) * shape.output),
          dy(y.size()), gradient(activation.size()), dh(h.size()) {}

    void compute(int step)
    {
        inputs(x.data(), x.size(), uint64_t(step) * x.size());
        a.forward(x.data(), h.data(), rows_);
        boundary.forward(h.data(), activation.data(), rows_);
        b.forward(activation.data(), y.data(), rows_);
        loss = loss_gradient(y.data(), dy.data(), y.size(), uint64_t(step) * y.size(), y.size());
        b.backward(activation.data(), y.data(), dy.data(), gradient.data(), rows_);
        boundary.backward(h.data(), activation.data(), gradient.data(), dh.data(), rows_);
        a.backward(x.data(), h.data(), dh.data(), nullptr, rows_);
    }

    void update()
    {
        a.update();
        boundary.update();
        b.update();
    }
};

class Stage {
    int rank_;
    Shape s_;
    int count_;
    std::unique_ptr<Layer<float>> a_, boundary_, b_;
    std::vector<float> x_, h_, y_, dy_, dh_;
    std::unique_ptr<Reference> reference_;
    static size_t elements(int rows, int columns, int count) { return size_t(rows) * columns * count; }

    void compare_layer(Layer<float>& layer, Layer<double>& ref, bool updated)
    {
        auto& maximum = updated ? error.parameter : error.parameter_gradient;
        const auto compare = [&](const auto& ours, const auto& expected) {
            for (size_t i = 0; i < ours.size(); ++i)
                Error::compare(maximum, ours[i], expected[i]);
        };
        if (updated) {
            compare(layer.weights, ref.weights);
            compare(layer.biases, ref.biases);
        } else {
            compare(layer.dw, ref.dw);
            compare(layer.db, ref.db);
        }
    }

public:
    Error error;
    double loss = 0;

    Stage(int rank, Shape shape, int count, bool check) : rank_(rank), s_(shape), count_(count)
    {
        if (rank == 0) {
            a_ = std::make_unique<Layer<float>>(s_.input, s_.hidden, true, 11);
            boundary_ = std::make_unique<Layer<float>>(s_.hidden, s_.boundary, true, 0x1000000);
            x_.resize(elements(s_.samples, s_.input, count));
            h_.resize(elements(s_.samples, s_.hidden, count));
            dh_.resize(elements(s_.samples, s_.hidden, 1));
        } else {
            b_ = std::make_unique<Layer<float>>(s_.boundary, s_.output, false, 0x2000000);
            y_.resize(elements(s_.samples, s_.output, count));
            dy_.resize(elements(s_.samples, s_.output, 1));
        }
        if (check)
            reference_ = std::make_unique<Reference>(s_, count_);
    }

    void begin(int step)
    {
        loss = 0;
        if (reference_)
            reference_->compute(step);
    }

    void forward(int step, int mb, float* activation)
    {
        if (rank_ == 0) {
            const size_t x_count = elements(s_.samples, s_.input, 1);
            auto* x = x_.data() + mb * x_count;
            auto* h = h_.data() + mb * elements(s_.samples, s_.hidden, 1);
            inputs(x, x_count, (uint64_t(step) * count_ + mb) * x_count);
            a_->forward(x, h, s_.samples);
            boundary_->forward(h, activation, s_.samples);
        } else {
            const size_t size = elements(s_.samples, s_.output, 1);
            auto* y = y_.data() + mb * size;
            b_->forward(activation, y, s_.samples);
            if (reference_)
                for (size_t i = 0; i < size; ++i)
                    Error::compare(error.output, y[i], reference_->y[mb * size + i]);
        }
    }

    void backward(int step, int mb, const float* activation, float* gradient)
    {
        const size_t size = elements(s_.samples, s_.boundary, 1);
        if (rank_ == 1) {
            const size_t y_count = elements(s_.samples, s_.output, 1);
            auto* y = y_.data() + mb * y_count;
            loss += loss_gradient(y, dy_.data(), y_count,
                                  (uint64_t(step) * count_ + mb) * y_count, y_count * count_);
            b_->backward(activation, y, dy_.data(), gradient, s_.samples);
        } else {
            auto* h = h_.data() + mb * elements(s_.samples, s_.hidden, 1);
            auto* x = x_.data() + mb * elements(s_.samples, s_.input, 1);
            boundary_->backward(h, activation, gradient, dh_.data(), s_.samples);
            a_->backward(x, h, dh_.data(), nullptr, s_.samples);
        }
        if (reference_)
            for (size_t i = 0; i < size; ++i)
                Error::compare(error.activation_gradient, gradient[i], reference_->gradient[mb * size + i]);
    }

    void finish()
    {
        if (reference_) {
            if (rank_ == 0) {
                compare_layer(*a_, reference_->a, false);
                compare_layer(*boundary_, reference_->boundary, false);
            } else {
                Error::compare(error.loss, loss, reference_->loss);
                compare_layer(*b_, reference_->b, false);
            }
        }
        if (rank_ == 0) {
            a_->update();
            boundary_->update();
        } else {
            b_->update();
        }
        if (reference_) {
            reference_->update();
            if (rank_ == 0) {
                compare_layer(*a_, reference_->a, true);
                compare_layer(*boundary_, reference_->boundary, true);
            } else {
                compare_layer(*b_, reference_->b, true);
            }
        }
    }
};
}
