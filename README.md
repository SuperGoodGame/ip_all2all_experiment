# all2all test

### 最终成功版本：
cd /home/jiahuawang/test/myfile/all_to_all
gpu14:
torchrun --nproc_per_node=1          --nnodes=2          --node_rank=1          --master_addr=10.2.13.1 --master_port=29500          test_all2all.py
gpu13:
torchrun --nproc_per_node=1          --nnodes=2          --node_rank=0          --master_addr=10.2.13.1 --master_port=29500          test_all2all.py



torchrun --nproc_per_node=2 \
         --nnodes=1 \
         --node_rank=1 \
         --rdzv_id=12345 \
         --rdzv_backend=c10d \
         --rdzv_endpoint="192.168.1.246:29500" \
         test_all2all.py


torchrun --nproc_per_node=2 \
         --nnodes=1 \
         --rdzv_id=12345 \
         --rdzv_backend=c10d \
         --rdzv_endpoint="10.0.14.1:29500" \
         test_all2all.py


torchrun --nproc_per_node=2 \
         --nnodes=1 \
         --rdzv_id=12345 \
         --rdzv_backend=c10d \
         --master_addr=10.2.14.1 --master_port=29500 \
         test_all2all.py


torchrun --nproc_per_node=2 \
         --nnodes=2 \
         --node_rank=0 \
         --master_addr=10.2.14.1 --master_port=29500 \
         test_all2all.py
torchrun --nproc_per_node=2 \
         --nnodes=2 \
         --node_rank=1 \
         --master_addr=10.2.14.1 --master_port=29500 \
         test_all2all.py
torchrun --nproc_per_node=2          --nnodes=2          --node_rank=0          --rdzv_id=12345          --rdzv_backend=c10d          --master_addr=10.0.14.1 --master_port=29500          test_all2all.py


torchrun --nproc_per_node=2          --nnodes=2          --node_rank=1          --master_addr=10.0.13.1 --master_port=29500          test_all2all.py

### 最终成功版本：
