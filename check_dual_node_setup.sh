#!/bin/bash
# 验证双节点配置是否正确

echo "=========================================="
echo "双节点配置验证"
echo "=========================================="
echo ""

NODE0_IP="10.0.14.1"
NODE1_IP="10.0.14.2"

echo "🔍 检查 Node 0 (本机)..."
echo ""

# 检查1: 网络接口
echo "1️⃣  检查 RDMA 设备..."
if command -v ibv_devices &>/dev/null; then
    ibv_devices
    DEVICE_COUNT=$(ibv_devices | grep -v "device" | wc -l)
    if [ $DEVICE_COUNT -ge 2 ]; then
        echo "✅ 找到 $DEVICE_COUNT 个 RDMA 设备"
    else
        echo "⚠️  只找到 $DEVICE_COUNT 个 RDMA 设备 (需要至少2个)"
    fi
else
    echo "❌ ibv_devices 命令不可用"
fi
echo ""

# 检查2: Monitor daemon
echo "2️⃣  检查 Monitor Daemon..."
if ps aux | grep -v grep | grep monitor_daemon &>/dev/null; then
    echo "✅ Monitor daemon 运行中"
else
    echo "❌ Monitor daemon 未运行"
    echo "   启动: cd /home/jiahuawang/test/myfile/monitor/build && ./monitor_daemon"
fi
echo ""

# 检查3: Mooncake master
echo "3️⃣  检查 Mooncake Master..."
if ps aux | grep -v grep | grep mooncake_master &>/dev/null; then
    echo "✅ Mooncake master 运行中"
else
    echo "❌ Mooncake master 未运行"
    echo "   启动: 参考 Mooncake 文档"
fi
echo ""

# 检查4: 到 Node 1 的连接
echo "4️⃣  检查到 Node 1 ($NODE1_IP) 的连接..."
if ping -c 1 -W 2 $NODE1_IP &>/dev/null; then
    echo "✅ 网络连通"
else
    echo "❌ 无法 ping 通 $NODE1_IP"
fi
echo ""

# 检查5: SSH 到 Node 1
echo "5️⃣  检查 SSH 连接..."
if command -v ssh &>/dev/null; then
    if timeout 5 ssh -o ConnectTimeout=3 -o StrictHostKeyChecking=no $NODE1_IP "echo 'OK'" &>/dev/null; then
        echo "✅ SSH 连接正常"
    else
        echo "⚠️  SSH 连接失败 (可能需要配置免密登录)"
        echo "   运行: ssh-copy-id $NODE1_IP"
    fi
else
    echo "⚠️  SSH 命令不可用"
fi
echo ""

# 检查6: Python 环境
echo "6️⃣  检查 Python 环境..."
if command -v python3 &>/dev/null; then
    PYTHON_VERSION=$(python3 --version 2>&1)
    echo "✅ $PYTHON_VERSION"
    
    # 检查必要的包
    if python3 -c "import torch" &>/dev/null; then
        echo "✅ PyTorch 已安装"
    else
        echo "❌ PyTorch 未安装"
    fi
    
    if python3 -c "import numpy, matplotlib" &>/dev/null; then
        echo "✅ NumPy 和 Matplotlib 已安装"
    else
        echo "⚠️  NumPy 或 Matplotlib 未安装 (用于结果分析)"
    fi
else
    echo "❌ Python3 未找到"
fi
echo ""

echo "=========================================="
echo "配置检查完成!"
echo "=========================================="
echo ""
echo "📝 建议的启动顺序:"
echo ""
echo "1. 在 Node 0 和 Node 1 分别启动 monitor_daemon"
echo "2. 在 Node 0 启动 mooncake_master"
echo "3. 运行测试:"
echo ""
echo "   方式A (自动): bash run_dual_node_evaluation.sh"
echo "   方式B (手动): 参考 DUAL_NODE_GUIDE.md"
echo ""
