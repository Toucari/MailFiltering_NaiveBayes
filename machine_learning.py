# 机器学习算法
import math
import numpy as np
from collections import defaultdict
from scipy.sparse import csr_matrix
import concurrent.futures



# ====================== TF-IDF+ngram向量化器 ======================
class TfidfNgramVectorizer:
    def __init__(self, stop_words=None, max_features=None, ngram_range=(1,1)):
        # max_features : 控制从原始文本中提取的初始特征数量
        if max_features is not None:
            if not isinstance(max_features, int) or max_features < 1:
                raise ValueError("max_features必须是正整数")
        # 训练时间与卡方检验特征选择数k第一相关，与特征数第二相关
        # 数据集邮件样本数约100k
        self.max_features = max_features  
        self.ngram_range = ngram_range  # N-gram范围，默认为1-gram
        self.stop_words = frozenset(stop_words) if stop_words else frozenset()  # 停用词导入，为空则空
        
        self.n_workers = 8       # 并行线程数
        self.chunk_size = 12000     # 每个线程处理的数据量

        self.vocab = {}  # 词汇表 {单词: 索引}
        self.idf = {}  # 逆文档频率 {单词: IDF值}
        self.doc_count = 0   # 文档总数


    def _generate_ngrams(self, words):
        words = [word.lower() if isinstance(word, str) and word.isalpha() else word for word in words]
        # 生成N-gram，兼容列表和字符串输入
        if isinstance(words, str):  # 如果是字符串则先分词
            words = words.split()

        min_n, max_n = self.ngram_range
        ngrams = []
        for n in range(min_n, max_n+1):
            for i in range(len(words)-n+1):
                ngram_components = words[i:i+n]
                # 过滤包含停用词的N-gram
                if not any(word in self.stop_words for word in ngram_components):
                    ngram = " ".join(ngram_components)
                    ngrams.append(ngram)
        return ngrams

    def fit(self, texts):
        # 计算词汇表和IDF值
        # 1. 统计词频和文档频率
        word_doc_count = defaultdict(int)  # 包含单词的文档数
        word_freq = defaultdict(int)  # 单词总出现次数（出现频率）
        total_docs = len(texts)  # 文档总数

        for text in texts:  # 遍历分词列表
            # 生成N-gram并统计
            if isinstance(text, list):  # 如果输入是分词列表
                words = self._generate_ngrams(text) 
            else:  # 如果输入是字符串
                words = self._generate_ngrams(text.split()) 
           
            # 统计文档频率（去重）
            unique_words = set(words) # 转为去重列表
            for word in unique_words:
                if word not in self.stop_words:
                    word_doc_count[word] += 1
            
            # 统计词频
            for word in words:
                if word not in self.stop_words:
                    word_freq[word] += 1

        # 2. 筛选高频词并构建词汇表
        sorted_words = sorted(word_freq.items(), key=lambda x: -x[1])
        if self.max_features:
            sorted_words = sorted_words[:self.max_features]
        self.vocab = {word: idx for idx, (word, _) in enumerate(sorted_words)}

        # 3. 计算IDF（平滑处理避免除零）
        for word in self.vocab:
            df = word_doc_count.get(word, 0)
            self.idf[word] = math.log((total_docs + 1) / (df + 1)) + 1

    # 将文本转换为TF-IDF稀疏矩阵
    def transform(self, texts):
        rows = []
        cols = []
        data = []

        for row_idx, text in enumerate(texts):
            word_counts = defaultdict(int)

            # 处理输入是列表或字符串的情况
            if isinstance(text, list):  # 如果是分词列表
                words = self._generate_ngrams(text) 
            else:  # 如果是字符串
                words = self._generate_ngrams(text.split())
            
            # 统计词频（基于N-gram）
            for word in text.split():
                if word in self.vocab:
                    word_counts[word] += 1

            total_words = sum(word_counts.values())
            if total_words == 0:
                continue  # 跳过空文档
            
            # 计算TF-IDF
            for word, count in word_counts.items():
                tf = count / total_words
                tfidf = tf * self.idf[word]
                col_idx = self.vocab[word]
                rows.append(row_idx)
                cols.append(col_idx)
                data.append(tfidf)

        # 构建稀疏矩阵
        shape = (len(texts), len(self.vocab))
        return csr_matrix((data, (rows, cols)), shape=shape)

    def get_feature_names(self):
        # 获取特征词列表（兼容性方法）
        return list(self.vocab.keys())


# ================== 词袋模型向量化器 ===================
class WordsBagVectorizer:
    def __init__(self, stop_words=None, max_features=None):
        self.vocab = {}
        self.stop_words = set(stop_words) if stop_words else set()
        self.max_features = max_features  # 词表限制

    def fit(self, texts):
        word_counts = defaultdict(int)
        for text in texts:
            words = text.split()
            for word in words:
                if word not in self.stop_words:
                    word_counts[word] += 1
        # 按词频排序并限制最大词表
        sorted_words = sorted(word_counts.items(), key=lambda x: -x[1])
        if self.max_features is not None:
            sorted_words = sorted_words[:self.max_features]
        self.vocab = {word: idx for idx, (word, _) in enumerate(sorted_words)}

    # 将文本转换为词袋向量
    def transform(self, texts):
        rows = []
        cols = []
        data = []
        for row_idx, text in enumerate(texts):
            words = text.split()
            for word in words:
                if word in self.vocab:
                    col_idx = self.vocab[word]
                    rows.append(row_idx)
                    cols.append(col_idx)
                    data.append(1)  # 使用词频或二进制计数
        return csr_matrix((data, (rows, cols)), shape=(len(texts), len(self.vocab)))


# ====================== 卡方检验特征选择器 ======================
class ChiSquareSelector:
    def __init__(self, k=10):
        self.k = k
        self.selected_features = None

    def _chi2(self, X, y):
        # 初始化线程池
        with concurrent.futures.ThreadPoolExecutor() as executor:
            # 将特征索引分块处理
            n_features = X.shape[1]
            futures = []
            chi_scores = np.zeros(n_features)
            
            # 定义每个线程的处理函数
            def _calc_chunk(start, end):
                chunk_scores = []
                for feature_idx in range(start, end):
                    # 处理稀疏矩阵
                    if hasattr(X, 'getcol'):
                        x_col = X.getcol(feature_idx).toarray().ravel()
                    else:
                        x_col = X[:, feature_idx]
                    
                    # 原始计算逻辑保持不变
                    observed = np.histogram2d(
                        y, x_col,  # 使用转换后的x_col
                        bins=(np.unique(y).size, 2)
                    )[0]
                    row_totals = observed.sum(axis=1)
                    col_totals = observed.sum(axis=0)
                    total = observed.sum()
                    
                    expected = np.outer(row_totals, col_totals) / (total + 1e-10)
                    expected = np.clip(expected, 1e-10, None)
                    
                    chi = np.sum((observed - expected)**2 / expected)
                    chunk_scores.append((feature_idx, chi))
                return chunk_scores
            
            # 拆分任务 (8个线程)
            chunk_size = (n_features + 7) // 8
            for i in range(8):
                start = i * chunk_size
                end = min((i+1)*chunk_size, n_features)
                futures.append(executor.submit(_calc_chunk, start, end))
            
            # 合并结果
            for future in concurrent.futures.as_completed(futures):
                for feature_idx, score in future.result():
                    chi_scores[feature_idx] = score
        
        return chi_scores.tolist()

    def fit(self, X, y):
        chi_scores = self._chi2(X, y)  # 保持原有调用方式
        top_indices = np.argsort(chi_scores)[-self.k:]
        self.selected_features = top_indices

    def transform(self, X):
        return X[:, self.selected_features]


# ====================== 投票分类器 ======================
class VotingClassifier:
    def __init__(self, estimators):
        # estimators: 列表，包含多个元组 (name, classifier)
        #             例如 [('nb1', NaiveBayes()), ('nb2', NaiveBayes())]
        #             对不同分类器的结果进行投票
        self.estimators = estimators

    def fit(self, X, y):
        # 训练所有基分类器
        for name, clf in self.estimators:
            clf.fit(X, y) 

    def predict(self, X):
        # 多数投票预测
        # 收集所有预测结果
        predictions = np.array([clf.predict(X) for _, clf in self.estimators])
        # 多数投票
        return np.apply_along_axis(lambda x: np.argmax(np.bincount(x)), axis=0, arr=predictions)

    def predict_proba(self, X):
        """返回投票分类器的平均概率"""
        if not self.estimators:
            raise ValueError("No estimators in voting classifier")
        
        # 收集所有基分类器的概率预测
        probas = [clf.predict_proba(X) for _, clf in self.estimators]
        
        # 计算平均概率
        avg_proba = np.mean(probas, axis=0)
        
        # 归一化确保概率和为1
        return avg_proba / np.sum(avg_proba, axis=1, keepdims=True)






# ====================== 快速朴素贝叶斯 ======================
class FastNaiveBayes:
    def __init__(self, alpha=1.0):
        self.alpha = alpha
        self.classes = None
        self.class_log_prior = None
        self.feature_log_prob = None

    def fit(self, X, y):
        X = csr_matrix(X)
        self.classes, counts = np.unique(y, return_counts=True)
        total = len(y)
        self.class_log_prior = np.log(counts / total)

        self.feature_log_prob = []
        for idx, c in enumerate(self.classes):
            X_c = X[y == c]
            smoothed = (X_c.sum(axis=0) + self.alpha).A1
            total_smoothed = smoothed.sum() + self.alpha * X.shape[1]
            self.feature_log_prob.append(np.log(smoothed / total_smoothed))

        self.feature_log_prob = np.vstack(self.feature_log_prob)

    def predict(self, X):
        X = csr_matrix(X)
        jll = X.dot(self.feature_log_prob.T) + self.class_log_prior
        return self.classes[np.argmax(jll, axis=1)]
    def predict_proba(self, X):
        """返回每个类别的预测概率"""
        if self.class_log_prior is None or self.feature_log_prob is None:
            raise ValueError("Model not fitted yet")
        
        X = csr_matrix(X)
        jll = X.dot(self.feature_log_prob.T) + self.class_log_prior
        
        # 计算softmax得到概率
        log_prob_x = np.log(np.sum(np.exp(jll), axis=1))
        probas = np.exp(jll - log_prob_x[:, np.newaxis])
        
        return probas

    
# ====================== 朴素贝叶斯分类器 ======================
class NaiveBayes:
    def __init__(self, alpha=1.0):
        if not isinstance(alpha, (int, float)):
            raise ValueError(f"alpha参数类型错误，应为数值型，实际获取：{type(alpha)}")
        self.alpha = alpha # 平滑参数
        self.class_probs = {}  # 类别先验概率
        self.feature_probs = {}  # 普通字典，用于存储特征条件概率

    def fit(self, X, y):
        if not isinstance(X, csr_matrix):
            X = csr_matrix(X)
        classes, counts = np.unique(y, return_counts=True)
        total_samples = len(y)
        self.class_probs = {cls: count / total_samples for cls, count in zip(classes, counts)}

        # 重构特征条件概率存储结构
        self.feature_probs = {}
        for cls in classes:
            self.feature_probs[cls] = {}
            cls_mask = (y == cls)
            X_cls = X[cls_mask]
            total_words_in_cls = X_cls.sum()
            vocab_size = X.shape[1]

            # 计算每个特征的条件概率
            feature_counts = X_cls.sum(axis=0).A1
            for feature_idx in range(X.shape[1]):
                prob = (feature_counts[feature_idx] + self.alpha) / (total_words_in_cls + self.alpha * vocab_size)
                self.feature_probs[cls][feature_idx] = prob

    def predict(self, X):
        predictions = []
        X = csr_matrix(X)
        for i in range(X.shape[0]):
            max_prob = -float('inf')
            best_class = None
            for cls in self.class_probs:
                log_prob = math.log(self.class_probs[cls])
                row = X.getrow(i)
                for feature_idx in row.indices:
                    # 处理特征不存在的情况
                    prob = self.feature_probs[cls].get(feature_idx, self.alpha)
                    log_prob += math.log(prob) * row.data[row.indices.tolist().index(feature_idx)]
                if log_prob > max_prob:
                    max_prob = log_prob
                    best_class = cls
            predictions.append(best_class)
        return np.array(predictions)
    def predict_proba(self, X):
        """返回每个类别的预测概率"""
        if not self.class_probs or not self.feature_probs:
            raise ValueError("Model not fitted yet")
        
        X = csr_matrix(X)
        probas = []
        for i in range(X.shape[0]):
            class_probs = {}
            row = X.getrow(i)
            
            for cls in self.class_probs:
                # 计算对数概率
                log_prob = math.log(self.class_probs[cls])
                for feature_idx in row.indices:
                    prob = self.feature_probs[cls].get(feature_idx, self.alpha)
                    log_prob += math.log(prob) * row.data[row.indices.tolist().index(feature_idx)]
                
                # 转换为概率
                class_probs[cls] = math.exp(log_prob)
            
            # 归一化概率
            total = sum(class_probs.values())
            normalized_probs = {cls: prob/total for cls, prob in class_probs.items()}
            probas.append([normalized_probs.get(cls, 0.0) for cls in sorted(self.class_probs.keys())])
        # np.array([
        #     [0.3, 0.7],  # 样本1
        #     [0.6, 0.4]   # 样本2
        #      ...
        # ])
        return np.array(probas)

# ====================== 评估指标aprf ======================
def accuracy(y_true, y_pred):
    correct = sum(1 for true, pred in zip(y_true, y_pred) if true == pred)
    return correct / len(y_true)

def precision(y_true, y_pred):
    tp = sum(1 for true, pred in zip(y_true, y_pred) if pred == 1 and true == 1)
    fp = sum(1 for true, pred in zip(y_true, y_pred) if pred == 1 and true == 0)
    return tp / (tp + fp + 1e-10)  # 避免除零

def recall(y_true, y_pred):
    tp = sum(1 for true, pred in zip(y_true, y_pred) if pred == 1 and true == 1)
    fn = sum(1 for true, pred in zip(y_true, y_pred) if pred == 0 and true == 1)
    return tp / (tp + fn + 1e-10)

def f1(y_true, y_pred):
    p = precision(y_true, y_pred)
    r = recall(y_true, y_pred)
    return 2 * p * r / (p + r + 1e-10)