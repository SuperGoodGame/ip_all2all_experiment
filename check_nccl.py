import torch
import torch.distributed as dist

# 检查 NCCL 是否可用 (PyTorch 能否找到并使用它)
is_nccl_available = dist.is_nccl_available()

if is_nccl_available:
    print("NCCL 后端可用。")
    try:
        # 尝试获取 NCCL 版本 (如果 PyTorch 版本支持)
        nccl_version = torch.cuda.nccl.version()
        print(f"找到 NCCL 版本: {nccl_version}")
    except AttributeError:
        print("无法直接获取 NCCL 版本号 (可能是 PyTorch 版本较旧)。")
    except Exception as e:
        print(f"尝试获取 NCCL 版本时出错: {e}")
else:
    print("NCCL 后端不可用。请检查安装或环境。")

# 检查 PyTorch 是否使用 CUDA 编译
is_cuda_available = torch.cuda.is_available()
print(f"CUDA 可用性: {is_cuda_available}")

if not is_cuda_available:
    print("警告: CUDA 不可用，NCCL 后端通常需要 CUDA 支持。")