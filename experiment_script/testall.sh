bash ./singleNIC_baseline.sh &> ../evalData/all2allunB_baseline.log
bash ./singleNIC_balance.sh &> ../evalData/all2allunB_balance.log
bash ./doubleNIC_baseline.sh &> ../evalData/all2allB_baseline.log
bash ./doubleNIC_balance.sh &> ../evalData/all2allB_balance.log


CUDA_VISIBLE_DEVICES=0,3 bash all2allunbalance_baseline.sh &> ../evalData/real_environment/all2allunbalance_baseline.log
CUDA_VISIBLE_DEVICES=0,3 bash all2allunbalance_balance.sh &> ../evalData/real_environment/all2allunbalance_balance.log