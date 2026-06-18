# 垃圾邮件识别
import jieba
import os
import pickle
from copy import deepcopy
from machine_learning import *
from train_model import *

# 模型版本管理
MODEL_VERSION = "1.0"

def checkData(checkdata=True):
    if checkdata:
        if not os.path.exists('./Data/train.xlsx'):
            print("[检查] 没有生成训练数据")
        else:
            print("[检查] 存在已有训练数据")
        if not os.path.exists('./Data/test.xlsx'):
            print("[检查] 没有生成测试数据")
        else:
            print("[检查] 存在已有测试数据")
        if not os.path.exists('./Data/train.npz'):
            print("[检查] 没有生成特征矩阵")
        else:
            print("[检查] 存在已有特征矩阵")
        if not os.path.exists('./Model/count_vectorizer.pkl'):
            print("[检查] 没有生成特征提取器")
        else:
            print("[检查] 存在已有特征提取器")
        if not os.path.exists('./Model/feature_selector.pkl'):
            print("[检查] 没有生成特征选择器")
        else:
            print("[检查] 存在已有特征提取器")
        if not os.path.exists('./Model/bayes.pkl'):

            print("[检查] 没有生成分类器")
        else:
            print("[检查] 存在已有分类器")

def BayesTest():
    inputs = ['您好，这里是‌快递理赔中心‌，系统显示您购买的XX商品在运输中丢失。根据平台政策，我们将对您进行双倍赔偿（约356元）。请您点击以下链接填写收款信息，并输入短信验证码完成身份验证。为保证时效，请在30分钟内完成操作，超时将视为自动放弃赔偿资格。']
    words = [' '.join(jieba.lcut(text)) for text in inputs]
    extractor = pickle.load(open('./Model/count_vectorizer.pkl', 'rb'))
    inputs_transformed = extractor.transform(words)
    selector = pickle.load(open('./Model/feature_selector.pkl', 'rb'))
    inputs_selected = selector.transform(inputs_transformed)
    estimator = pickle.load(open('./Model/bayes.pkl', 'rb'))
    y_preds = estimator.predict(inputs_selected)
    print('标签:', y_preds)

def BayesJudge(content): # 输入数据
    inputs = [content]
    words = [' '.join(jieba.lcut(text)) for text in inputs]
    extractor = pickle.load(open('./Model/count_vectorizer.pkl', 'rb'))
    inputs_transformed = extractor.transform(words)
    selector = pickle.load(open('./Model/feature_selector.pkl', 'rb'))
    inputs_selected = selector.transform(inputs_transformed)
    estimator = pickle.load(open('./Model/bayes.pkl', 'rb'))
    y_preds = estimator.predict(inputs_selected)
    print('标签:', y_preds)


# 邮件检查
def emailCheck(content, threashold=0.999,force_recheck=False):
    """集成邮件头处理和英文优化的检测函数"""
    # 惰性加载模型 (函数属性存储)
    if not hasattr(emailCheck, '_models') or force_recheck:
        try:
            model_dir = os.path.join(os.path.dirname(__file__), 'Model')
            if not os.path.exists(model_dir):
                os.makedirs(model_dir)
                
            emailCheck._models = {
                'vec': pickle.load(open(os.path.join(model_dir, 'count_vectorizer.pkl'), 'rb')),
                'sel': pickle.load(open(os.path.join(model_dir, 'feature_selector.pkl'), 'rb')),
                'clf': pickle.load(open(os.path.join(model_dir, 'bayes.pkl'), 'rb'))
            }
        except Exception as e:
            print(f"Model Error: {e}")
            print("没有模型可用，正在重新训练...")
            # 创建默认模型
            update_model(retrain=True)
            emailCheck._models = {
                'vec': pickle.load(open(os.path.join(model_dir, 'count_vectorizer.pkl'), 'rb')),
                'sel': pickle.load(open(os.path.join(model_dir, 'feature_selector.pkl'), 'rb')),
                'clf': pickle.load(open(os.path.join(model_dir, 'bayes.pkl'), 'rb'))
            }

    # 输入有效性检查
    if not isinstance(content, str) or not content.strip():
        return 0

    try:
        # 邮件头处理 (分割线为两个换行符)
        body = process_email(content)  # 取正文并转小写
        
        # 使用tokenize_mixed进行分词
        words = ' '.join(tokenize_mixed(body))
        
        # 特征转换
        vectorized = emailCheck._models['vec'].transform([' '.join(words)])
        selected = emailCheck._models['sel'].transform(vectorized)
        
        # 获取预测概率并应用阈值
        proba = emailCheck._models['clf'].predict_proba(selected)[0][1]
        return 1 if proba > threashold else 0  # 将阈值从默认0.5调整到0.8
    
    except Exception as e:
        print(f"Error in emailCheck: {e}")
        return 0  # 异常时默认正常邮件


if __name__ == '__main__':
    BayesJudge()