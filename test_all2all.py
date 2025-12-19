# test_all_to_all.py
# (内容与上一回答中的代码完全相同，这里省略以保持简洁)
# ...
# 它的核心是在一个循环里不断调用 dist.all_to_all_single(...)
# ...
import torch
import torch.distributed as dist
import os
import time

def setup_distributed():
    if not dist.is_initialized():
        dist.init_process_group(backend="nccl")
    
    world_size = dist.get_world_size()
    rank = dist.get_rank()
    local_rank = int(os.environ['LOCAL_RANK'])
    device = f'cuda:{local_rank}'
    print(device)
    torch.cuda.set_device(device)
    return rank, world_size, device

def run_traffic_generator(rank, world_size, device):
    dtype = torch.float32
    print(f"Rank {rank}: 流量生成器已启动，开始循环执行 all_to_all...")
    while True:
        # 1. 只让 rank 0 生成 traffic matrix，然后广播给所有进程
        if rank == 0:
            traffic_matrix = torch.randint(
                low=100 * 1024 * 1024,
                high=128 * 1024 * 1024,
                size=(world_size, world_size),
                device=device,
                dtype=torch.int64
            )
        else:
            traffic_matrix = torch.empty((world_size, world_size), device=device, dtype=torch.int64)
        dist.broadcast(traffic_matrix, src=0)

        # 2. 每个 rank 的 output_splits 是 traffic_matrix[rank]
        my_output_splits_count = traffic_matrix[rank]
        # 3. 每个 rank 的 input_splits 是 traffic_matrix[:, rank]
        my_input_splits_count = traffic_matrix[:, rank]

        output_splits_list = my_output_splits_count.tolist()
        input_splits_list = my_input_splits_count.tolist()

        total_send_elements = sum(output_splits_list)
        total_recv_elements = sum(input_splits_list)

        send_tensor = torch.randn(
            (total_send_elements,),
            device=device,
            dtype=dtype
        )
        recv_tensor = torch.empty(
            (total_recv_elements,),
            device=device,
            dtype=dtype
        )

        print(f"Rank {rank}: My planned sends (output_splits): {output_splits_list}")
        print(f"Rank {rank}: My expected receives (input_splits): {input_splits_list}")

        dist.barrier()
        dist.all_to_all_single(
            send_tensor,recv_tensor,
            output_splits_list,
            input_splits_list
        )

        if rank == 0:
            print(f"[Traffic Gen] Rank 0: 完成一次 all_to_all 循环。")

        time.sleep(1)

def main():
    print('begin')
    rank, world_size, device = setup_distributed()
    run_traffic_generator(rank, world_size, device)
    dist.destroy_process_group()

if __name__ == "__main__":
    main()