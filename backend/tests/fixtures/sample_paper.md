Attention Is All You Need

Ashish Vaswani, Noam Shazeer



Google Brain, 2017

摘要：本文提出 Transformer 架构，检索增强生成是自然语言处理的研究热点之一。

# 1 Introduction

The dominant sequence transduction models are based on complex recurrent or convolutional neural networks.

![Figure 1](images/abcdef123456.jpg)

The Transformer follows this overall architecture using stacked self-attention.

## 1.1 Background

The goal of reducing sequential computation remains a fundamental challenge.

## 1.2 Motivation

Attention mechanisms have become an integral part of compelling sequence modeling.

# 2 Model Architecture

The Transformer uses an encoder-decoder structure.

## 2.1 Attention

An attention function maps a query and a set of key-value pairs to an output.

### 2.1.1 Scaled Dot-Product Attention

We compute the dot products of the query with all keys, divide by $\sqrt{d_k}$.

$$
\text{Attention}(Q, K, V) = \text{softmax}\left(\frac{QK^T}{\sqrt{d_k}}\right)V

$$

### 2.1.2 Multi-Head Attention

Multi-head attention allows the model to jointly attend to information from different subspaces.

| Model | BLEU | Params |
|-------|------|--------|
| Transformer (base) | 27.3 | 65M |
| Transformer (big) | 28.4 | 213M |

# 3 Training

We trained on 8 NVIDIA P100 GPUs.

```python
# This comment starts with a hash and must not become a heading
def attention(query, key, value):
    scores = query @ key.T  # matmul
    return softmax(scores) @ value
```

# 4 Conclusion

In this work, we introduced the Transformer, the first sequence transduction model based entirely on attention.

# 5 Experiments

We evaluate the Transformer on English-German translation and report accuracy.

## 5.1 Ablation Study

The ablation study measures each component's contribution to accuracy.

| Variant | Accuracy |
|---------|----------|
| Base model | 91.2 |
| + Multi-head attention | 93.5 |
