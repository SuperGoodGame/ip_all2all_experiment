import torch
import torch.distributed as dist
import os
import sys

# (请确保你的环境已经设置了分布式所需的 MASTER_ADDR, MASTER_PORT 等)
# 或者使用 torchrun 启动

def setup_distributed(backend="nccl"):
    """初始化Pytorch分布式环境"""
    if not dist.is_initialized():
        # 尝试从环境变量初始化 (如果使用 torchrun 会自动设置)
        rank = int(os.environ.get('RANK', -1))
        world_size = int(os.environ.get('WORLD_SIZE', -1))
        local_rank = int(os.environ.get('LOCAL_RANK', -1))

        if rank == -1 or world_size == -1:
            print("错误：RANK 和 WORLD_SIZE 环境变量未设置。请使用 torchrun 或手动设置。")
            sys.exit(1)

        print(f"Initializing process group with rank={rank}, world_size={world_size}, backend={backend}")
        dist.init_process_group(backend=backend)
    
    world_size = dist.get_world_size()
    rank = dist.get_rank()

    # 设置设备 (如果可用)
    if torch.cuda.is_available():
        if local_rank == -1:
            local_rank = rank % torch.cuda.device_count() # 简单分配
        device = f'cuda:{local_rank}'
        torch.cuda.set_device(device)
        print(f"Rank {rank} using device {device}")
    else:
        device = 'cpu'
        print(f"Rank {rank} using CPU")

    return rank, world_size, device

def test_all_to_all_single(rank, world_size, device):
    """官方风格的 all_to_all_single 测试"""
    dtype = torch.float32

    # --- 关键：构造满足全局一致性的 split sizes ---
    # 1. 每个 Rank 先随机决定自己要发给别人的量 (output_splits)
    #    为了可复现和简单，我们用 rank相关的确定性值代替随机
    output_splits_list = [(rank + i + 1) * 10 for i in range(world_size)] # 示例: Rank 0 -> [10, 20], Rank 1 -> [20, 30]

    # 2. 使用 all_gather 收集所有人的 output_splits
    #    注意：这里收集的是 Python list 对象，更灵活
    all_output_splits = [None] * world_size
    dist.all_gather_object(all_output_splits, output_splits_list)
    # all_output_splits 在所有 Rank 上现在都是 [[10, 20], [20, 30]] (假设 world_size=2)

    # 3. 根据收集到的全局信息，计算自己的 input_splits
    #    Rank i 的 input_splits[j] 等于 all_output_splits[j][i] (Rank j 发给 Rank i 的量)
    input_splits_list = [all_output_splits[j][rank] for j in range(world_size)]
    # 示例: Rank 0 -> input_splits = [all_output_splits[0][0], all_output_splits[1][0]] = [10, 20]
    #       Rank 1 -> input_splits = [all_output_splits[0][1], all_output_splits[1][1]] = [20, 30]

    # 4. 准备发送和接收张量
    total_send_elements = sum(output_splits_list)
    total_recv_elements = sum(input_splits_list)

    send_tensor = torch.arange(total_send_elements, dtype=dtype, device=device) + rank * 1000 # 用 arange 方便验证
    recv_tensor = torch.empty(total_recv_elements, dtype=dtype, device=device)

    # --- 打印验证信息 (和我们之前的代码类似) ---
    print(f"\nRank {rank}: --- Before all_to_all_single ---")
    print(f"Rank {rank}: send_tensor size = {send_tensor.shape[0]}, sum(output_splits) = {sum(output_splits_list)}")
    print(f"Rank {rank}: recv_tensor size = {recv_tensor.shape[0]}, sum(input_splits) = {sum(input_splits_list)}")
    print(f"Rank {rank}: output_splits = {output_splits_list}")
    print(f"Rank {rank}: input_splits  = {input_splits_list}")
    print(f"Rank {rank}: send_tensor data = {send_tensor.cpu().numpy()}")
    dist.barrier()

    # --- 执行 all_to_all_single ---
    print(f"Rank {rank}: Calling all_to_all_single...")
    dist.all_to_all_single(
        recv_tensor,
        send_tensor,
        output_splits_list,
        input_splits_list
    )
    print(f"Rank {rank}: all_to_all_single finished.")
    dist.barrier()

    # --- 打印结果并验证 ---
    print(f"\nRank {rank}: --- After all_to_all_single ---")
    print(f"Rank {rank}: recv_tensor data = {recv_tensor.cpu().numpy()}")

    # --- 手动验证结果 (示例 for world_size=2) ---
    if world_size == 2:
        expected_data = []
        # 数据应该来自 Rank 0 发给我的部分
        rank0_sends_to_me_size = all_output_splits[0][rank]
        rank0_sends_tensor = torch.arange(sum(all_output_splits[0]), dtype=dtype) + 0 * 1000
        # 找到 Rank 0 发给我的数据块
        offset = sum(all_output_splits[0][:rank])
        expected_data.append(rank0_sends_tensor[offset : offset + rank0_sends_to_me_size])
        
        # 数据应该来自 Rank 1 发给我的部分
        rank1_sends_to_me_size = all_output_splits[1][rank]
        rank1_sends_tensor = torch.arange(sum(all_output_splits[1]), dtype=dtype) + 1 * 1000
        # 找到 Rank 1 发给我的数据块
        offset = sum(all_output_splits[1][:rank])
        expected_data.append(rank1_sends_tensor[offset : offset + rank1_sends_to_me_size])
        
        expected_tensor = torch.cat(expected_data).to(device)
        
        if torch.equal(recv_tensor, expected_tensor):
            print(f"Rank {rank}: Verification PASSED!")
        else:
            print(f"Rank {rank}: Verification FAILED!")
            print(f"Rank {rank}: Expected: {expected_tensor.cpu().numpy()}")
            print(f"Rank {rank}: Received: {recv_tensor.cpu().numpy()}")


def main():
    # 使用 NCCL (GPU) 或 Gloo (CPU)
    backend = "nccl" if torch.cuda.is_available() else "gloo"
    rank, world_size, device = setup_distributed(backend)
    
    test_all_to_all_single(rank, world_size, device)
    
    # 清理
    dist.destroy_process_group()
    print(f"Rank {rank} finished and cleaned up.")

if __name__ == "__main__":
    # 需要使用 torchrun 启动
    # 例如: torchrun --nproc_per_node=2 your_script_name.py
    main()