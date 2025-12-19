#!/bin/bash
# 多主机部署前的配置检查脚本

echo "========================================"
echo "多主机部署配置检查"
echo "========================================"
echo ""

# 颜色定义
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# 检查函数
check_pass() {
    echo -e "${GREEN}✅ $1${NC}"
}

check_fail() {
    echo -e "${RED}❌ $1${NC}"
}

check_warn() {
    echo -e "${YELLOW}⚠️  $1${NC}"
}

# ========================================
# 1. 检查基本环境
# ========================================
echo "1. 检查基本环境"
echo "----------------------------------------"

# 检查是否有 GPU
if command -v nvidia-smi &> /dev/null; then
    GPU_COUNT=$(nvidia-smi --list-gpus | wc -l)
    check_pass "检测到 $GPU_COUNT 个 GPU"
    nvidia-smi --query-gpu=name,memory.total --format=csv,noheader | nl
else
    check_fail "未检测到 GPU 或 nvidia-smi 不可用"
fi

echo ""

# 检查 Python 和必要的包
echo "2. 检查 Python 环境"
echo "----------------------------------------"

if command -v python &> /dev/null; then
    PYTHON_VERSION=$(python --version 2>&1)
    check_pass "Python: $PYTHON_VERSION"
else
    check_fail "未找到 Python"
fi

# 检查 PyTorch
if python -c "import torch" 2>/dev/null; then
    TORCH_VERSION=$(python -c "import torch; print(torch.__version__)")
    check_pass "PyTorch: $TORCH_VERSION"
    
    if python -c "import torch; assert torch.cuda.is_available()" 2>/dev/null; then
        check_pass "CUDA 可用"
    else
        check_warn "CUDA 不可用"
    fi
else
    check_fail "PyTorch 未安装"
fi

# 检查 LMCache
if python -c "import lmcache" 2>/dev/null; then
    check_pass "LMCache 已安装"
else
    check_fail "LMCache 未安装"
fi

# 检查 Mooncake
if python -c "from mooncake.store import MooncakeDistributedStore" 2>/dev/null; then
    check_pass "Mooncake Python 包已安装"
else
    check_fail "Mooncake Python 包未安装"
fi

echo ""

# ========================================
# 3. 检查网络配置
# ========================================
echo "3. 检查网络配置"
echo "----------------------------------------"

# 获取本机 IP
LOCAL_IP=$(hostname -I | awk '{print $1}')
check_pass "本机 IP: $LOCAL_IP"

# 检查网络工具
if command -v nc &> /dev/null; then
    check_pass "nc (netcat) 可用"
else
    check_warn "nc (netcat) 不可用，建议安装: sudo apt-get install netcat"
fi

if command -v ping &> /dev/null; then
    check_pass "ping 可用"
else
    check_fail "ping 不可用"
fi

echo ""

# ========================================
# 4. 检查必要的文件
# ========================================
echo "4. 检查项目文件"
echo "----------------------------------------"

REQUIRED_FILES=(
    "mixed_all2all_kv_connector.py"
    "run_node0.sh"
    "run_node1.sh"
)

for file in "${REQUIRED_FILES[@]}"; do
    if [ -f "$file" ]; then
        check_pass "$file 存在"
    else
        check_fail "$file 不存在"
    fi
done

echo ""

# ========================================
# 5. 交互式配置检查
# ========================================
echo "5. 多主机配置检查"
echo "----------------------------------------"

read -p "你是在主机 A (节点 0) 还是主机 B (节点 1)? [0/1]: " NODE_RANK

if [ "$NODE_RANK" = "0" ]; then
    echo ""
    echo "主机 A (节点 0) 配置检查:"
    echo ""
    
    read -p "主机 A 的 IP 地址 [默认: $LOCAL_IP]: " MASTER_ADDR
    MASTER_ADDR=${MASTER_ADDR:-$LOCAL_IP}
    
    echo ""
    echo "需要在主机 A 上启动 Mooncake master server:"
    echo "  cd /path/to/Mooncake"
    echo "  ./build/mooncake-transfer-engine/bin/mooncake_master_server \\"
    echo "      --metadata_server http://$MASTER_ADDR:8080/metadata"
    echo ""
    
    read -p "Mooncake master server 是否已启动? [y/N]: " MASTER_RUNNING
    if [[ $MASTER_RUNNING =~ ^[Yy]$ ]]; then
        # 检查端口
        if nc -zv $MASTER_ADDR 50051 2>&1 | grep -q succeeded; then
            check_pass "Mooncake master server (端口 50051) 正在运行"
        else
            check_warn "无法连接到端口 50051，请检查 master server"
        fi
    else
        check_warn "请先启动 Mooncake master server"
    fi
    
    echo ""
    echo "准备启动主机 A:"
    echo "  bash run_node0.sh"
    
elif [ "$NODE_RANK" = "1" ]; then
    echo ""
    echo "主机 B (节点 1) 配置检查:"
    echo ""
    
    read -p "主机 A 的 IP 地址: " MASTER_ADDR
    
    if [ -z "$MASTER_ADDR" ]; then
        check_fail "必须提供主机 A 的 IP 地址"
        exit 1
    fi
    
    echo ""
    echo "测试到主机 A 的网络连接..."
    if ping -c 1 -W 2 $MASTER_ADDR &> /dev/null; then
        check_pass "可以 ping 通主机 A ($MASTER_ADDR)"
    else
        check_fail "无法 ping 通主机 A ($MASTER_ADDR)"
        echo "  请检查网络连接和防火墙设置"
    fi
    
    echo ""
    echo "检查主机 A 的 Mooncake master server..."
    if nc -zv $MASTER_ADDR 50051 2>&1 | grep -q succeeded; then
        check_pass "可以连接到主机 A 的 Mooncake master server"
    else
        check_warn "无法连接到主机 A 的端口 50051"
        echo "  请确保主机 A 的 Mooncake master server 正在运行"
        echo "  并且防火墙允许端口 50051"
    fi
    
    echo ""
    echo "检查 PyTorch 分布式端口..."
    if nc -zv $MASTER_ADDR 29500 2>&1 | grep -q succeeded; then
        check_warn "端口 29500 已被占用，可能需要更换端口"
    else
        check_pass "端口 29500 可用"
    fi
    
    echo ""
    echo "准备启动主机 B:"
    echo "  export MASTER_ADDR=$MASTER_ADDR"
    echo "  bash run_node1.sh"
    
else
    check_fail "无效的节点编号，请输入 0 或 1"
    exit 1
fi

echo ""
echo "========================================"
echo "配置检查完成"
echo "========================================"
echo ""
echo "📝 注意事项:"
echo "  1. 确保两台主机可以互相访问"
echo "  2. 主机 A 必须先启动 Mooncake master server"
echo "  3. 两个节点需要在 10 秒内启动程序"
echo "  4. 确保防火墙允许端口 29500 和 50051"
echo ""
