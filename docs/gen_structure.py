from graphviz import Digraph

def create_system_structure():
    dot = Digraph(comment='System Structure', 
                format='png',
                engine='dot',
                graph_attr={'rankdir': 'TB', 'nodesep': '0.6'},
                node_attr={'style': 'filled', 'fillcolor': '#E3F2FD', 'fontname': 'SimSun'})
    
    # 创建节点
    dot.node('root', 'MailFiltering_NaiveBayes\n(项目根目录)', shape='folder')
    dot.node('dataset', 'DataSet\n(原始数据集)', shape='folder')
    dot.node('processed', 'Data\n(处理数据)', shape='folder')
    dot.node('model', 'Model\n(模型文件)', shape='folder')
    dot.node('docs', 'docs\n(文档图表)', shape='folder')
    dot.node('code', 'mail_identification.py\n(主程序代码)', shape='note')
    
    # 数据集子结构
    with dot.subgraph(name='cluster_dataset') as c:
        c.attr(label='TREC06数据集结构')
        c.node('trec06c', 'trec06c\n(垃圾邮件集)', shape='folder')
        c.node('trec06p', 'trec06p\n(正常邮件集)', shape='folder')
        c.node('full_index', 'full/index\n(索引文件)', shape='note')
        c.node('data_dir', 'data\n(邮件存储目录)', shape='folder')
        c.node('sample_path', 'data/001/001\n(示例邮件路径)', shape='note')
    
    # 生成文件
    dot.node('train_data', 'train.xlsx\n(清洗后数据)', shape='note')
    dot.node('model_file', 'bayes.pkl\n(训练模型)', shape='note')
    dot.node('diagram', '*.dot\n(流程图文件)', shape='note')
    
    # 连接关系
    dot.edges([
        ('root', 'dataset'),
        ('root', 'processed'),
        ('root', 'model'),
        ('root', 'docs'),
        ('root', 'code'),
        ('dataset', 'trec06c'),
        ('dataset', 'trec06p'),
        ('trec06c', 'full_index'),
        ('trec06c', 'data_dir'),
        ('data_dir', 'sample_path'),
        ('processed', 'train_data'),
        ('model', 'model_file'),
        ('docs', 'diagram')
    ])
    
    # 设置虚线样式
    dot.edge('processed', 'train_data', style='dashed')
    dot.edge('model', 'model_file', style='dashed')
    dot.edge('docs', 'diagram', style='dashed')
    
    # 对齐设置
    with dot.subgraph() as s:
        s.attr(rank='same')
        s.node('trec06c')
        s.node('trec06p')
    
    with dot.subgraph() as s:
        s.attr(rank='same')
        s.node('full_index')
        s.node('data_dir')
    
    # 生成文件
    dot.render(
        directory='h:\\SZCU\\biyelunwen\\MailFiltering_NavieBayes\\docs',
        filename='system_structure',
        cleanup=True
    )

if __name__ == '__main__':
    create_system_structure()