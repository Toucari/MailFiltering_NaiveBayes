# 垃圾邮件识别
import sys
import jieba
import os
import pandas
import re
import time 
import pickle
import numpy as np
from scipy.sparse import csr_matrix
from machine_learning import *
from nltk.tokenize import word_tokenize
from data_process import *
from load_trec06_dataset import *
from nltk.tokenize import word_tokenize
from urlextract import URLExtract
from concurrent.futures import ThreadPoolExecutor
from tqdm import tqdm

GLOBAL_TRAIN_DATA = None
GLOBAL_TEST_DATA = None

# 数据预处理
def dataPreProcessing(initexcel=False,max_used_samples=120000,test_size=5000):
    """整合的数据预处理"""
    global GLOBAL_TRAIN_DATA, GLOBAL_TEST_DATA
    
    # 如果initexcel为True，强制删除现有文件
    if initexcel:

        if os.path.exists('./Data/cache/trec06_cache.pkl'):
            os.remove('./Data/cache/trec06_cache.pkl')

    # 判断是否需要重新生成
    if not os.path.exists('./Data/train.xlsx') or not os.path.exists('./Data/test.xlsx'):
        raw_data = load_trec06_file()
        GLOBAL_TRAIN_DATA, GLOBAL_TEST_DATA = data_shuffling(raw_data, max_used_samples=max_used_samples,test_size=test_size)
        print("[数据清洗] 开始清洗训练集...")
        GLOBAL_TRAIN_DATA = DataCleaning(GLOBAL_TRAIN_DATA,'train')
        print("[数据清洗] 开始清洗测试集...")
        GLOBAL_TEST_DATA = DataCleaning(GLOBAL_TEST_DATA,'test')
    else:
        # 从文件加载
        GLOBAL_TRAIN_DATA = pandas.read_excel('./Data/train.xlsx').fillna("")
        GLOBAL_TRAIN_DATA = GLOBAL_TRAIN_DATA.to_dict('list')
        GLOBAL_TEST_DATA = pandas.read_excel('./Data/test.xlsx').fillna("")
        GLOBAL_TEST_DATA = GLOBAL_TEST_DATA.to_dict('list')
    
    return GLOBAL_TRAIN_DATA, GLOBAL_TEST_DATA





# 提取特征词
def parallel_process(data_list, process_func, num_threads=4, desc="Processing"):
    """
    通用的多线程处理函数
    
    Args:
        data_list: 要处理的数据列表
        process_func: 处理函数，接受单个数据项作为输入
        num_threads: 线程数，默认为4
        desc: 进度条描述文字
    
    Returns:
        处理后的结果列表
    """
    results = []
    with ThreadPoolExecutor(max_workers=num_threads) as executor:
        # 提交所有任务并获取future对象
        futures = [executor.submit(process_func, item) for item in data_list]
        # 使用tqdm显示进度
        for future in tqdm(futures, total=len(data_list), desc=desc):
            try:
                result = future.result()
                results.append(result)
            except Exception as e:
                print(f"Error processing item: {e}")
                results.append(None)
    return results

def extractFeatureWords(emailContentList, method='tfidf', ngram_range=(1,3), max_features=8000, reextract = True):  
    if reextract:
        vectorizer = TfidfNgramVectorizer(max_features=max_features)
        emailContentList = [str(text) if not isinstance(text, str) else text 
                        for text in emailContentList]
        print(f"[特征提取] 使用方法: {method}, ngram范围: {ngram_range}")
        if method not in ['tfidf', 'words_bag']:
            method = 'tfidf'  # 默认使用tfidf
        
        # method: 'tfidf' 或 'words_bag'
        if os.path.exists('./Data/train.npz'):  
            os.remove('./Data/train.npz')  # 如果存在则删除
        if os.path.exists('./Model/count_vectorizer.pkl'):
            os.remove('./Model/count_vectorizer.pkl')  # 如果存在则删除

        print("[分词开始] 开始对训练数据分词...")
        # 使用多线程处理分词
        words = parallel_process(
            emailContentList,
            lambda text: ' '.join(tokenize_mixed(text)),
            num_threads=8,  # 可以根据CPU核心数调整
            desc="[分词进度]"
        )
        # 统计分词后的字符串数量
        words_total = 0
        for s in words:
            if len(s.strip()) == 0:
                continue
            else:
                for word in s:
                    words_total += 1
        print('[分词完毕] 分词后的总词量:', words_total)  
        # 读取停用词表
        stops_cn = [word.strip() for word in open('./stopwords.txt', encoding='utf-8')]
        stops_en = [word.strip() for word in open('./stopwords_en.txt', encoding='utf-8')]
        stops = stops_cn + stops_en
        print("[特征提取] 开始处理分词集...")
        # 使用TF-IDF结合n-gram进行关键词提取
        cv = TfidfNgramVectorizer()
        if method == 'tfidf':
            print(f"[特征提取] 您选择了tfidf+（{ngram_range[0]}-{ngram_range[1]}）gram的方法进行关键词提取...")
            cv = TfidfNgramVectorizer(
                stop_words=stops,
                max_features=max_features,
                ngram_range=ngram_range
            )
        elif method == 'words_bag':
            print(f"[特征提取] 您选择了词袋模型的方法进行关键词提取...")
            cv = WordsBagVectorizer(
                stop_words=stops,
                max_features=max_features
            )
        cv.fit(words)
        print(f"[特征提取] 完成，特征数: {len(cv.vocab)}")
        # print('示例特征词:', list(cv.vocab.keys())[:10])
        if method == 'tfidf':
            print(f"[特征提取] 正在将文本转换为TF-IDF稀疏矩阵")
        elif method == 'words_bag':
            print(f"[特征提取] 正在将文本转换为词袋向量")
        result = cv.transform(words)
        print("[特征提取] 正在保存为稀疏矩阵...")
        # 保存为稀疏矩阵
        np.savez_compressed('./Data/train.npz',
                            data=result.data,
                            indices=result.indices,
                            indptr=result.indptr,
                            shape=result.shape,
                            max_features=vectorizer.max_features)
        pickle.dump(cv, open('./Model/count_vectorizer.pkl', 'wb'))  # 保存特征提取器
        del words, result  # 显式释放内存
        print("[特征提取] 保存完毕")
        print("******文本特征值提取与数值化处理完毕******")

# 贝叶斯分类器训练
def BayesTrain(labels, classifier_type='nb', params={'alpha': 1.0,
                'estimators': 
                [{'type': 'nb', 'alpha': 1.0}, {'type': 'fast_nb', 'alpha': 1.0}]
                } , feature_k=500):
    if not os.path.exists('./Data/train.npz'):
        print("[训练] 没有生成特征矩阵")
        sys.exit()
    params = params if params is not None else {}
    # 加载max_features
    loader = np.load('./Data/train.npz', allow_pickle=True)
    max_features = int(loader['max_features'])
    # 验证逻辑
    if feature_k > max_features:
        print(f"[校验] k值自动修正 {feature_k}->{max_features}")
        feature_k = max_features
    elif feature_k <= 0:
        raise ValueError("k值必须大于0")
    
    print('[训练] 模型开始训练......')
    # 加载稀疏矩阵
    result = csr_matrix((loader['data'], loader['indices'], loader['indptr']),
                        shape=loader['shape'])

    print('[训练] 卡方检验最大k值: ', feature_k)

    print('[训练] 开始卡方检验特征选择...')
    # 确保特征选择器不改变样本数量
    selector = ChiSquareSelector(k=feature_k)
    selector.fit(result, labels)
    inputs_selected = selector.transform(result)

    # 分类器选择
    if classifier_type == 'nb':
        alpha = params.get('alpha', 1.0) # 获取alpha，否则默认1.0
        print(f"[DEBUG] 使用平滑系数 alpha={alpha}")  # 调试输出
        estimator = NaiveBayes(alpha=alpha)
    elif classifier_type == 'voting':
        # 定义基分类器
        estimators = []
        # estimators: 列表，包含多个元组 (name, classifier)
        #             例如 [('nb_alpha:1', NaiveBayes()), ('fast_nb_1', FastNaiveBayes())]
        for est_cfg in params.get('estimators', []):
            if est_cfg['type'] == 'nb':
                clf = NaiveBayes(alpha=est_cfg.get('alpha', 1.0))
            elif est_cfg['type'] == 'fast_nb':
                clf = FastNaiveBayes(alpha=est_cfg.get('alpha', 1.0))
            estimators.append((f"{est_cfg['type']}_alpha:{est_cfg['alpha']}", clf))
        estimator = VotingClassifier(estimators)
    elif classifier_type == 'fast_nb':
        alpha = params.get('alpha', 1.0)
        print(f"[DEBUG] 使用平滑系数 alpha={alpha}")  # 调试输出
        estimator = FastNaiveBayes(alpha=alpha)
    else:
        raise ValueError(f"无效的分类器类型: {classifier_type}")

    estimator.fit(inputs_selected, labels)

    # 保存模型
    pickle.dump(estimator, open('./Model/bayes.pkl', 'wb')) 
    pickle.dump(selector, open('./Model/feature_selector.pkl', 'wb')) # 保存卡方特征选择器
    print('******训练结束******')

    # 资源释放
    if 'estimator' in locals():
        del estimator
    if 'selector' in locals():
        del selector


def update_model(retrain=False,test_size=5000,max_used_samples=120000):
    global MODEL_VERSION
    # 总计时开始
    total_start = time.perf_counter()
    if retrain or not os.path.exists('./Model/bayes.pkl'):
        train_data, test_data = dataPreProcessing(initexcel=True,test_size=test_size,max_used_samples=max_used_samples)
        extractFeatureWords(train_data['content'])
        BayesTrain(train_data['type'])
        MODEL_VERSION = str(float(MODEL_VERSION) + 0.1)
    total_time = time.perf_counter() - total_start
    print(f"\n[模型更新耗时] {total_time:.2f}s")


# 模型评估
def evaluate_model():
    print('[评估] 开始评估模型......')
    global GLOBAL_TEST_DATA
    if not GLOBAL_TEST_DATA:
        GLOBAL_TEST_DATA = DataCleaning(pandas.read_excel('./Data/test.xlsx').to_dict('list'))
    test_data = GLOBAL_TEST_DATA
    true_labels = test_data['type']
    extractor = pickle.load(open('./Model/count_vectorizer.pkl', 'rb'))
    # 使用多线程处理分词
    words = parallel_process(
        test_data['content'],
        lambda text: ' '.join(tokenize_mixed(text)),
        num_threads=8,
        desc="[评估分词进度]"
    )
    test_inputs = extractor.transform(words)
    selector = pickle.load(open('./Model/feature_selector.pkl', 'rb'))
    test_inputs_selected = selector.transform(test_inputs)
    estimator = pickle.load(open('./Model/bayes.pkl', 'rb'))
    pred_labels = estimator.predict(test_inputs_selected)

    # 计算指标
    a = accuracy(true_labels, pred_labels)
    p = precision(true_labels, pred_labels)
    r = recall(true_labels, pred_labels)
    f = f1(true_labels, pred_labels)

    print(f"准确率: {a:.4f}")
    print(f"精确率: {p:.4f}")
    print(f"召回率: {r:.4f}")
    print(f"F1值: {f:.4f}")
    print('******评估结束******')
    return {
        'accuracy': round(a, 4),
        'precision': round(p, 4),
        'recall': round(r, 4),  
        'f1': round(f, 4)
    }