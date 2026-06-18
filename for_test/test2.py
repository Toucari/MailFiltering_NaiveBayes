# #主程序
import mail_identification


# train_data = {} # 训练数据字典


[train_data, test_data] = mail_identification.dataPreProcessing(True)
# train_data =  [0]# 调用数据预处理函数
mail_identification.extractFeatureWords(train_data['content']) # 文本数值化
mail_identification.BayesTrain(train_data['type']) # 朴素贝叶斯模型训练
mail_identification.BayesTest(test_data['content'])