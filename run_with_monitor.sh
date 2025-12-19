#!/bin/bash
# run_with_monitor.sh - 启动 monitor daemon 并运行混合测试

set -e

# 颜色
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

echo "========================================"
echo "Mixed All2All + KV Cache Test with Monitor"
echo "========================================"

# 1. 启动 monitor daemon
echo -e "${YELLOW}[Step 1] Starting monitor daemon...${NC}"
cd /home/jiahuawang/test/myfile/monitor

# 清理旧的共享内存
rm -f /dev/shm/rdma_traffic_monitor_shm
rm -f /dev/shm/sem.rdma_traffic_monitor_sem

# 启动 daemon
LD_LIBRARY_PATH=. ./monitor_daemon &
MONITOR_PID=$!
echo "Monitor daemon started with PID: $MONITOR_PID"

# 等待初始化
sleep 3

# 检查是否运行
if ! kill -0 $MONITOR_PID 2>/dev/null; then
    echo -e "${RED}ERROR: Monitor daemon failed to start${NC}"
    exit 1
fi

echo -e "${GREEN}Monitor daemon is running${NC}"
echo ""

# 2. 切换到测试目录
cd /home/jiahuawang/test/myfile/all_to_all

# 3. 激活环境并运行测试
echo -e "${YELLOW}[Step 2] Running mixed test with monitoring...${NC}"
echo "Duration: ${RUN_DURATION:-60} seconds"
echo ""

# 使用 lmcache_env 环境
source ~/miniconda3/bin/activate lmcache_env

# 运行测试
export WORLD_SIZE=${WORLD_SIZE:-2}
export RUN_DURATION=${RUN_DURATION:-60}
export MASTER_SERVER=${MASTER_SERVER:-"10.0.14.1:50052"}
export MC_METADATA_SERVER=${MC_METADATA_SERVER:-"http://10.0.14.1:8080/metadata"}

if [ $WORLD_SIZE -eq 1 ]; then
    # 单卡测试
    CUDA_VISIBLE_DEVICES=0 python3 mixed_all2all_kv_with_monitor.py
else
    # 多卡测试
    torchrun --nproc_per_node=$WORLD_SIZE --master_addr=127.0.0.1 --master_port=29500 \
        mixed_all2all_kv_with_monitor.py
fi

TEST_EXIT_CODE=$?

echo ""
echo -e "${YELLOW}[Step 3] Stopping monitor daemon...${NC}"
kill $MONITOR_PID 2>/dev/null || true
wait $MONITOR_PID 2>/dev/null || true

if [ $TEST_EXIT_CODE -eq 0 ]; then
    echo -e "${GREEN}Test completed successfully!${NC}"
else
    echo -e "${RED}Test failed with exit code $TEST_EXIT_CODE${NC}"
fi

echo "========================================"
exit $TEST_EXIT_CODE
