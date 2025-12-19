#!/bin/bash
# 快速测试环境变量控制是否工作

echo "=========================================="
echo "Quick Test: Environment Variable Control"
echo "=========================================="
echo ""

cd /home/jiahuawang/test/myfile/all_to_all

# 测试1: 静态选择
echo ">>> Test 1: Static Selection (MOONCAKE_USE_STATIC_DEVICE_SELECTION=1)"
export MOONCAKE_USE_STATIC_DEVICE_SELECTION=1
export RUN_DURATION=10
export DEVICE_NAME="rocep26s0f0,rocep62s0f0"

timeout 15 bash -c "torchrun --nproc_per_node=1 --nnodes=1 --node_rank=0 \
    --master_addr=127.0.0.1 --master_port=29500 \
    mixed_all2all_kv_with_monitor.py 2>&1 | grep -E '\[EVAL-BASELINE\]|\[EVAL\] LOCAL'" || true

echo ""
echo ">>> Test 2: Dynamic Selection (MOONCAKE_USE_STATIC_DEVICE_SELECTION=0)"
export MOONCAKE_USE_STATIC_DEVICE_SELECTION=0

timeout 15 bash -c "torchrun --nproc_per_node=1 --nnodes=1 --node_rank=0 \
    --master_addr=127.0.0.1 --master_port=29500 \
    mixed_all2all_kv_with_monitor.py 2>&1 | grep -E '\[Monitor\] Selected|\[EVAL\] LOCAL'" || true

echo ""
echo "=========================================="
echo "Quick test completed!"
echo "=========================================="
echo ""
echo "Expected output:"
echo "  Test 1: Should see '[EVAL-BASELINE] Static selection'"
echo "  Test 2: Should see '[Monitor] Selected least loaded device'"
