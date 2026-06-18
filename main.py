# 手动训练.py
import mail_identification as mi
import time 

def main():
    # 总计时开始
    total_start = time.perf_counter()

    # 数据准备阶段
    data_start = time.perf_counter()
    print("开始数据预处理...")
    train_data, test_data = mi.dataPreProcessing(initexcel=False,
                                                 test_size=5000,
                                                 max_used_samples=120000)  # 强制重新生成数据集
    print(f"训练数据量: {len(train_data['content'])}")
    data_time = time.perf_counter() - data_start
    print(f"[耗时] 数据准备: {data_time:.2f}s")

    # 特征提取阶段
    feature_start = time.perf_counter()
    print("开始提取特征词...")
    mi.extractFeatureWords(
        train_data['content'], 
        method='tfidf', 
        ngram_range=(1,3), 
        max_features=8000,
        reextract=False
    )
    feature_time = time.perf_counter() - feature_start
    print(f"[耗时] 特征提取: {feature_time:.2f}s")

    # 模型训练阶段
    train_start = time.perf_counter()
    print("开始训练朴素贝叶斯模型...")
    mi.BayesTrain(
        train_data['type'],
        classifier_type='nb',
        feature_k=5000,
        params={'alpha': 1.0,
                'estimators': 
                [{'type': 'nb', 'alpha': 1.0}, 
                 {'type': 'fast_nb', 'alpha': 1.0}]
                }  # 显式指定超参数
    )
    train_time = time.perf_counter() - train_start
    print(f"[耗时] 模型训练: {train_time:.2f}s")

    # 模型评估阶段
    eval_start = time.perf_counter()
    print("开始模型评估...")
    mi.evaluate_model()
    eval_time = time.perf_counter() - eval_start
    print(f"[耗时] 模型评估: {eval_time:.2f}s")

    # 总耗时
    total_time = time.perf_counter() - total_start
    print(f"\n[总耗时] {total_time:.2f}s")
    print(f"各阶段占比: 数据({data_time/total_time:.1%}) 特征({feature_time/total_time:.1%}) 训练({train_time/total_time:.1%}) 评估({eval_time/total_time:.1%})")

if __name__ == "__main__":
    main()
    # mi.evaluate_model()