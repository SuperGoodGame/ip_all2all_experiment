#!/bin/bash
# run_mixed_test_with_monitor.sh - 运行混合测试并监控 RDMA 流量

set -e

# 默认参数
RUN_DURATION=${RUN_DURATION:-60}
MASTER_SERVER=${MASTER_SERVER:-"10.0.14.1:50052"}
LOCAL_HOSTNAME=${LOCAL_HOSTNAME:-"10.0.14.1"}
MC_METADATA_SERVER=${MC_METADATA_SERVER:-"http://127.0.0.1:8080/metadata"}
PROTOCOL=${PROTOCOL:-"rdma"}
DEVICE_NAME=${DEVICE_NAME:-"rocep26s0f0,rocep62s0f0"}

# 颜色输出
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo "========================================"
echo "RDMA Traffic Monitor Mixed Test"
echo "========================================"
echo ""

# # 1. 检查 monitor daemon 是否在运行
# echo -e "${YELLOW}[Step 1]${NC} Checking monitor daemon..."
# if pgrep -f monitor_daemon > /dev/null; then
#     echo -e "${GREEN}Monitor daemon is already running${NC}"
# else
#     echo -e "${YELLOW}Starting monitor daemon...${NC}"
#     cd /home/jiahuawang/test/myfile/monitor
#     LD_LIBRARY_PATH=. ./monitor_daemon &
#     MONITOR_PID=$!
#     echo "Monitor daemon started with PID: $MONITOR_PID"
    
#     # 等待 monitor 初始化
#     sleep 2
    
#     # 检查是否启动成功
#     if ! kill -0 $MONITOR_PID 2>/dev/null; then
#         echo -e "${RED}Failed to start monitor daemon${NC}"
#         exit 1
#     fi
    
#     echo -e "${GREEN}Monitor daemon started successfully${NC}"
# fi

# echo ""

# 2. 设置环境变量
echo -e "${YELLOW}[Step 2]${NC} Setting up environment..."
export RUN_DURATION=$RUN_DURATION
export MASTER_SERVER=$MASTER_SERVER
export LOCAL_HOSTNAME=$LOCAL_HOSTNAME
export MC_METADATA_SERVER=$MC_METADATA_SERVER
export PROTOCOL=$PROTOCOL
export DEVICE_NAME=$DEVICE_NAME

echo "  RUN_DURATION: $RUN_DURATION seconds"
echo "  MASTER_SERVER: $MASTER_SERVER"
echo "  PROTOCOL: $PROTOCOL"
echo "  DEVICE_NAME: $DEVICE_NAME"
echo ""

# 3. 运行混合测试
echo -e "${YELLOW}[Step 3]${NC} Running mixed All2All + KV test with monitoring..."
cd /home/jiahuawang/test/myfile/all_to_all

# 根据 world_size 启动
WORLD_SIZE=${WORLD_SIZE:-2}
if [ $WORLD_SIZE -eq 1 ]; then
    # 单卡测试
    CUDA_VISIBLE_DEVICES=0 python3 mixed_all2all_kv_with_monitor.py
else
    # 多卡测试
    torchrun --nproc_per_node=$WORLD_SIZE mixed_all2all_kv_with_monitor.py
fi

echo ""
echo -e "${GREEN}[Done]${NC} Test completed!"

# 4. 可选：停止 monitor daemon
if [ "${STOP_MONITOR:-yes}" = "yes" ] && [ ! -z "$MONITOR_PID" ]; then
    echo ""
    echo -e "${YELLOW}Stopping monitor daemon...${NC}"
    kill $MONITOR_PID 2>/dev/null || true
    sleep 1
    echo -e "${GREEN}Monitor daemon stopped${NC}"
fi

echo "========================================"
