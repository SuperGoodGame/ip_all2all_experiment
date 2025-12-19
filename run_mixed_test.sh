#!/bin/bash
# 运行混合 all2all 和 KV 测试的脚本

# 设置环境变量
export PROTOCOL=${PROTOCOL:-"tcp"}
export DEVICE_NAME=${DEVICE_NAME:-""}
export MC_METADATA_SERVER=${MC_METADATA_SERVER:-"http://127.0.0.1:8080/metadata"}
export MASTER_SERVER=${MASTER_SERVER:-"127.0.0.1:50051"}
export RUN_DURATION=${RUN_DURATION:-"60"}

# 日志目录
LOG_DIR="./mixed_test_logs"
mkdir -p $LOG_DIR

# 获取时间戳
TIMESTAMP=$(date +%Y%m%d_%H%M%S)

# GPU 数量（world size）
NUM_GPUS=${NUM_GPUS:-2}

echo "=========================================="
echo "Mixed All2All and KV Test"
echo "=========================================="
echo "NUM_GPUS: $NUM_GPUS"
echo "PROTOCOL: $PROTOCOL"
echo "DEVICE_NAME: $DEVICE_NAME"
echo "MASTER_SERVER: $MASTER_SERVER"
echo "MC_METADATA_SERVER: $MC_METADATA_SERVER"
echo "RUN_DURATION: $RUN_DURATION seconds"
echo "LOG_DIR: $LOG_DIR"
echo "=========================================="

# 使用 torchrun 启动多进程
torchrun \
    --nproc_per_node=$NUM_GPUS \
    --nnodes=1 \
    --node_rank=0 \
    --master_addr=localhost \
    --master_port=29500 \
    mixed_all2all_kv.py \
    2>&1 | tee "${LOG_DIR}/mixed_test_${TIMESTAMP}.log"

echo ""
echo "Test completed. Log saved to ${LOG_DIR}/mixed_test_${TIMESTAMP}.log"
