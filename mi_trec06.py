# mi_trec06.py
import os
import re
import jieba
import numpy as np
import pickle
from machine_learning import TfidfNgramVectorizer, ChiSquareSelector, NaiveBayes, accuracy, precision, recall, f1

def load_stopwords():
    """加载中英文停用词表"""
    stops_cn = set(open('./stopwords.txt', encoding='utf-8').read().split())
    stops_en = set(open('./stopwords_en.txt', encoding='utf-8').read().split())
    return stops_cn.union(stops_en)

def parse_index_file(dataset_path):
    """解析TREC06索引文件"""
    index_path = os.path.join(dataset_path, "full", "index")
    contents, labels = [], []
    
    with open(index_path, 'r', encoding='latin-1') as f:
        for line in f:
            # 处理可能的非标准空格分隔（例如多个空格或制表符）
            parts = re.split(r'\s+', line.strip(), maxsplit=1)
            if len(parts) < 2:
                continue
            
            label, rel_path = parts[0].lower(), parts[1]
            mail_path = os.path.normpath(os.path.join(os.path.dirname(index_path), rel_path))
            
            try:
                with open(mail_path, 'r', encoding='latin-1') as mail_file:
                    # 提取邮件正文（跳过头部）
                    content = mail_file.read().split('\n\n', 1)[-1] if '\n\n' in mail_file.read() else mail_file.read()
                    contents.append(content)
                    labels.append(1 if label == "spam" else 0)
            except Exception as e:
                print(f"加载文件失败 {mail_path}: {str(e)}")
    
    return contents, labels

def tokenize_mixed(text):
    """混合中英文分词"""
    tokens = []
    # 分割中英文片段
    for part in re.findall(r'[a-zA-Z]+|[\u4e00-\u9fa5]+', text):
        if re.match(r'^[a-zA-Z]+$', part):
            tokens.append(part.lower())  # 英文转小写
        else:
            tokens.extend(jieba.lcut(part))  # 中文分词
    
    # 生成1-2 gram
    ngrams = []
    for n in (1, 2):
        for i in range(len(tokens)-n+1):
            ngrams.append(' '.join(tokens[i:i+n]))
    return ngrams

def stratified_split(y, test_ratio=1/31):
    """分层抽样划分数据集"""
    y = np.asarray(y)
    indices = {0: np.where(y == 0)[0], 1: np.where(y == 1)[0]}
    
    train_idx, test_idx = [], []
    for cls in indices:
        np.random.shuffle(indices[cls])
        split = int(len(indices[cls]) * (1 - test_ratio))
        train_idx.extend(indices[cls][:split])
        test_idx.extend(indices[cls][split:])
    
    return np.array(train_idx), np.array(test_idx)

def train_evaluate(dataset_paths=('./DataSet/trec06c', './DataSet/trec06p')):
    # 加载数据集
    all_contents, all_labels = [], []
    for path in dataset_paths:
        contents, labels = parse_index_file(path)
        all_contents.extend(contents)
        all_labels.extend(labels)
    
    # 划分训练测试集
    train_idx, test_idx = stratified_split(all_labels)
    X_train = [all_contents[i] for i in train_idx]
    y_train = np.array(all_labels)[train_idx]
    X_test = [all_contents[i] for i in test_idx]
    y_test = np.array(all_labels)[test_idx]
    
    # 特征工程
    vectorizer = TfidfNgramVectorizer(
        stop_words=load_stopwords(),
        max_features=2000,
        ngram_range=(1,2)
    )
    vectorizer.fit(X_train)
    X_train_vec = vectorizer.transform(X_train)
    X_test_vec = vectorizer.transform(X_test)
    
    # 特征选择
    selector = ChiSquareSelector(k=1500)
    selector.fit(X_train_vec, y_train)
    X_train_selected = selector.transform(X_train_vec)
    X_test_selected = selector.transform(X_test_vec)
    
    # 训练模型
    model = NaiveBayes(alpha=0.5)
    model.fit(X_train_selected, y_train)
    
    # 评估模型
    y_pred = model.predict(X_test_selected)
    
    print(f"准确率: {accuracy(y_test, y_pred):.4f}")
    print(f"精确率: {precision(y_test, y_pred):.4f}")
    print(f"召回率: {recall(y_test, y_pred):.4f}")
    print(f"F1值: {f1(y_test, y_pred):.4f}")
    
    # 保存模型
    with open('./Model/trec_model.pkl', 'wb') as f:
        pickle.dump({
            'vectorizer': vectorizer,
            'selector': selector,
            'model': model
        }, f)

if __name__ == "__main__":
    # 同时处理中英文数据集
    train_evaluate()
