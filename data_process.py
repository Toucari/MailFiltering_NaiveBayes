# 数据处理
import os
import pandas
import random
import re
from collections import defaultdict
from bs4 import BeautifulSoup
from tqdm import tqdm
import jieba
from urlextract import URLExtract
from nltk import word_tokenize

GLOBAL_TRAIN_DATA = None
GLOBAL_TEST_DATA = None

#checked
def data_shuffling(data_dict, test_size=5000, max_used_samples=120000):
    
    """
    数据集分层随机抽样函数
    
    将数据集按照中英文和垃圾/正常邮件进行分层,并进行随机抽样划分训练集和测试集。
    保持各层样本比例,并支持对训练集规模进行限制。
    
    参数:
        data_dict (dict): 包含 'content' 和 'type' 的原始数据字典
        test_size (int): 测试集样本数量,默认5000
        max_used_samples (int): 训练集最大样本数量,默认120000
    
    返回:
        tuple: (训练集字典, 测试集字典)
        每个字典包含 'content' 和 'type' 两个键
    """
    global GLOBAL_TRAIN_DATA, GLOBAL_TEST_DATA

    # 语言检测函数
    def _detect_lang(text):
        """通过汉字比例判断中英文"""
        chn_chars = len(re.findall(r'[\u4e00-\u9fff]', text))
        total_chars = max(1, len(text))
        return 'zh' if chn_chars/total_chars > 0.3 else 'en'

    # 构造四维分层：中文垃圾/正常，英文垃圾/正常
    lang_labels = [_detect_lang(t) for t in data_dict['content']]
    compound_labels = [
        f"{lang}_{'spam' if t == 1 else 'ham'}" 
        for t, lang in zip(data_dict['type'], lang_labels)
    ]

    # 分层索引字典 {label: [indices]}
    layer_indices = defaultdict(list)
    for idx, label in enumerate(compound_labels):
        layer_indices[label].append(idx)

    # 计算各层测试样本数
    total_test = test_size
    layer_counts = {k: len(v) for k, v in layer_indices.items()}
    test_quota = {
        k: max(1, int(total_test * v/sum(layer_counts.values()))) 
        for k, v in layer_counts.items()
    }

    # 分层抽样
    test_indices = []
    for label, indices in layer_indices.items():
        random.shuffle(indices)
        test_num = min(test_quota[label], len(indices))
        test_indices.extend(indices[:test_num])

    # 构建训练集
    all_indices = set(range(len(data_dict['content'])))
    train_indices = list(all_indices - set(test_indices))
    
    # 应用训练集最大限制（保持语言比例）
    if len(train_indices) > max_used_samples:
        zh_ratio = len([i for i in train_indices if 'zh_' in compound_labels[i]]) / len(train_indices)
        keep_zh = int(max_used_samples * zh_ratio)
        keep_en = max_used_samples - keep_zh
        
        zh_train = [i for i in train_indices if 'zh_' in compound_labels[i]]
        en_train = [i for i in train_indices if 'en_' in compound_labels[i]]
        train_indices = zh_train[:keep_zh] + en_train[:keep_en]
        random.shuffle(train_indices)

    # 构建最终数据集（保持原有结构）
    def _build_subset(indices):
        return {
            'content': [data_dict['content'][i] for i in indices],
            'type': [data_dict['type'][i] for i in indices]
        }

    GLOBAL_TRAIN_DATA = _build_subset(train_indices)
    GLOBAL_TEST_DATA = _build_subset(test_indices)
    
    return GLOBAL_TRAIN_DATA, GLOBAL_TEST_DATA


# checked
# 训练数据清洗
def DataCleaning(data_dict, data_type=None):
    """
    数据字典批量处理函数
    
    功能：
    1. 批量处理邮件内容
    2. 过滤无效内容
    3. 去重处理
    4. 数据保存
    
    Args:
        data_dict (dict): 包含'content'和'type'键的数据字典
        data_type (str, optional): 数据类型，可选值：'train', 'test'
        
    Returns:
        dict: 处理后的数据字典
    """
    def save_cleaned_data(df, data_type):
        """
        安全保存清洗后的数据
        
        Args:
            df (pandas.DataFrame): 要保存的数据框
            data_type (str): 数据类型
            
        Raises:
            Exception: 保存失败时抛出异常
        """
        save_path = {
            'train': './Data/train.xlsx',
            'test': './Data/test.xlsx'
        }.get(data_type, './Data/unknown.xlsx')
        
        try:
            # 使用临时文件避免写入中断
            temp_path = save_path.replace('.xlsx', '_temp.xlsx')
            
            # 确保Data目录存在
            os.makedirs('./Data', exist_ok=True)
            
            # 使用openpyxl引擎保存
            df.to_excel(temp_path, index=False, engine='openpyxl')
            
            # 原子操作替换文件
            if os.path.exists(save_path):
                os.remove(save_path)
            os.rename(temp_path, save_path)
            print(f"[数据保存] 成功保存到 {save_path}")
            
        except Exception as e:
            print(f"[错误] 保存失败: {str(e)}")
            # 回滚临时文件
            if os.path.exists(temp_path):
                os.remove(temp_path)
            raise

    try:
        print(f"[数据处理] 开始处理{data_type if data_type else 'unknown'}数据集...")
        total_count = len(data_dict['content'])
        print(f"[数据处理] 总邮件数: {total_count}")
        
        # 初始化结果字典
        cleaned_data = {'content': [], 'type': []}
        empty_count = 0
        
        # 批量处理邮件
        for i, content in tqdm(enumerate(data_dict['content']), 
                             total=total_count,
                             desc="[数据处理] 邮件清洗进度",
                             unit="封"):
            # 使用process_email函数处理邮件
            cleaned = process_email(str(content) if content is not None else "")
            
            # 过滤无效内容
            if len(cleaned.strip()) < 1:
                empty_count += 1
                continue
            
            # 添加到结果字典
            cleaned_data['content'].append(cleaned)
            cleaned_data['type'].append(data_dict['type'][i])
        
        print(f"[数据处理] 清洗后有效邮件数: {len(cleaned_data['content'])}")
        print(f"[数据处理] 过滤空邮件数: {empty_count}")
        
        # 转换为DataFrame并去重
        df = pandas.DataFrame(cleaned_data)
        # original_count = len(df)
        # df.drop_duplicates(inplace=True)
        # duplicate_count = original_count - len(df)
        
        # if duplicate_count > 0:
        #     print(f"[数据处理] 去重后减少: {duplicate_count}条重复记录")
        
        # 保存数据
        if data_type in ['train', 'test']:
            save_cleaned_data(df, data_type)
        else:
            print("[警告] 未指定数据类型，将保存为unknown.xlsx")
            save_cleaned_data(df, 'unknown')
        
        # 转换回字典格式
        return df.to_dict('list')
        
    except Exception as e:
        print(f"[错误] 数据处理失败: {str(e)}")
        # 保存错误信息
        try:
            os.makedirs('./Data', exist_ok=True)
            error_path = './Data/error_content.txt'
            with open(error_path, 'w', encoding='utf-8') as f:
                f.write(f"错误信息: {str(e)}\n\n")
                f.write("原始数据:\n")
                f.write(str(data_dict))
            print(f"[错误恢复] 已将错误信息和原始数据保存至 {error_path}")
        except Exception as save_error:
            print(f"[错误] 保存错误信息失败: {str(save_error)}")
        
        # 返回空的数据字典
        return {'content': [], 'type': []}

#checked
def tokenize_mixed(text):
    """
    单条文本的分词处理函数
    
    Args:
        text (str): 待分词的文本
        
    Returns:
        list: 分词结果列表
    """
    
    def preprocess_entities(text):
        """预处理特殊实体，返回处理后的文本和占位符映射"""
        placeholder_map = {}
        extractor = URLExtract()
        # 处理URL
        urls = extractor.find_urls(text)
        for i, url in enumerate(urls):
            placeholder = f" URL_ENT_{i} "
            text = text.replace(url, placeholder)
            placeholder_map[placeholder.strip()] = "URL_PLACEHOLDER"
            
        # 处理邮箱
        emails = re.findall(r'\b[\w\.-]+@[\w\.-]+\.\w+\b', text)
        for i, email in enumerate(emails):
            placeholder = f" EMAIL_ENT_{i} "
            text = text.replace(email, placeholder)
            placeholder_map[placeholder.strip()] = "EMAIL_PLACEHOLDER"
            
        return text, placeholder_map
    
    def split_text_chunks(text):
        """将文本分割成不同类型的块"""
        return re.findall(r'''
            (?:[a-zA-Z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)*) |  # 邮箱
            (?:https?://\S+|www\.\S+|\b\w+\.(?:com|net|org)\b) |                        # URL
            (?:[\u4e00-\u9fff]+) |                                                       # 中文
            (?:[a-zA-Z]+(?:['][a-zA-Z]+)?) |                                            # 英文单词（含缩写）
            (?:[0-9]+(?:\.[0-9]+)?) |                                                    # 数字
            (?:[^\s\u4e00-\u9fff\w]+)                                                    # 其他字符
        ''', text, re.VERBOSE | re.IGNORECASE)
    
    def process_chinese(text):
        """处理中文文本"""
        try:
            # 使用paddle模式提高分词准确性
            return jieba.lcut(text, use_paddle=True)
        except Exception as e:
            print(f"[警告] 中文分词失败: {str(e)}")
            # 降级使用普通模式
            return jieba.lcut(text)
    
    def process_english(text):
        """处理英文文本"""
        try:
            # 统一缩写和连字符的处理
            text = re.sub(r"(?<=\w)'(?=\w)", "'", text)
            return word_tokenize(text, preserve_line=True)
        except Exception as e:
            print(f"[警告] 英文分词失败: {str(e)}")
            # 简单的空格分割作为后备方案
            return text.split()
    
    try:
        # 确保输入是字符串
        if not isinstance(text, str):
            text = str(text) if text is not None else ""
        
        # 1. 预处理特殊实体
        processed_text, placeholder_map = preprocess_entities(text)
        
        # 2. 文本分块
        chunks = split_text_chunks(processed_text)
        
        # 3&4. 分块类型判断和处理
        tokens = []
        for chunk in chunks:
            chunk = chunk.strip()
            if not chunk:
                continue
                
            # 处理占位符
            if chunk in placeholder_map:
                tokens.append(placeholder_map[chunk])
                continue
            
            # 中文处理
            if re.match(r'^[\u4e00-\u9fff]+$', chunk):
                tokens.extend(process_chinese(chunk))
                
            # 英文处理
            elif re.match(r'^[a-zA-Z]+(?:\'[a-zA-Z]+)?$', chunk):
                tokens.extend(process_english(chunk))
                
            # 数字处理
            elif re.match(r'^[0-9]+(?:\.[0-9]+)?$', chunk):
                tokens.append('NUM_PLACEHOLDER')
                
            # 其他字符处理
            else:
                # 保留基本标点符号
                if re.match(r'^[.,!?;:，。！？；：、]$', chunk):
                    tokens.append(chunk)
        
        return tokens
        
    except Exception as e:
        print(f"[错误] 分词处理失败: {str(e)}")
        # 返回安全的默认值
        return []


#checked
def process_email(raw_mail):
    """
    邮件清洗函数，按照流程图设计实现以下功能：
    1. 提取邮件正文
    2. HTML内容处理
    3. 文本清理
    
    Args:
        raw_mail (str): 原始邮件内容
        
    Returns:
        str: 清洗后的文本内容
    """
    def html_to_text(html_content):
        """
        安全的HTML到文本转换，处理以下内容：
        - 移除不可见元素（script, style等）
        - 处理换行标签
        - 提取纯文本
        
        Args:
            html_content (str): HTML格式的内容
            
        Returns:
            str: 提取的纯文本
        """
        from bs4 import SoupStrainer
        # 只解析必要标签以提升速度
        parse_tags = ['p', 'div', 'article', 'span', 'td', 'section', 'main']
        strainer = SoupStrainer(parse_tags)
        try:
            # 使用lxml解析器提高性能
            soup = BeautifulSoup(html_content, 'lxml', parse_only=strainer)
            
            # 移除不可见元素
            invisible_tags = ['script', 'style', 'head', 'meta', 'noscript', 
                            'header', 'footer', 'nav']
            for tag in soup(invisible_tags):
                tag.decompose()
            
            # 处理特殊标签
            for br in soup.find_all(['br', 'hr']):
                br.replace_with('\n')
            for p in soup.find_all(['p', 'div']):
                p.append('\n')
                
            # 提取文本并规范化空白
            text = soup.get_text(separator=' ', strip=True)
            return re.sub(r'\n{3,}', '\n\n', text)
        except Exception as e:
            print(f"[警告] HTML解析失败: {str(e)}")
            return html_content

    def extract_email_body(content):
        """
        提取邮件正文，使用以下方法：
        1. MIME分隔符识别
        2. 空行分割
        3. 正文边界检测
        
        Args:
            content (str): 完整邮件内容
            
        Returns:
            str: 提取的邮件正文
        """
        # 处理None或非字符串输入
        if not isinstance(content, str):
            content = str(content) if content is not None else ""
            
        # 尝试MIME类型分割
        mime_headers = [
            'Content-Type: text/plain',
            'Content-Type: text/html',
            'Content-Transfer-Encoding:',
            'MIME-Version:'
        ]
        
        # 查找最后一个MIME头部
        last_header_pos = -1
        for header in mime_headers:
            pos = content.rfind(header)
            if pos > last_header_pos:
                last_header_pos = pos
        
        if last_header_pos != -1:
            # 找到头部后的第一个空行
            content = content[last_header_pos:]
            blank_line = re.search(r'\n\s*\n', content)
            if blank_line:
                return content[blank_line.end():]
        
        # 如果没有MIME头部，查找第一个实质性内容
        separators = re.compile(r'(\n{2,}|\r\n{2,})')
        matches = list(separators.finditer(content))
        
        if matches:
            # 选择最可能的正文起始位置
            for match in matches:
                possible_body = content[match.end():]
                if len(possible_body.strip()) > 50:  # 确保有足够内容
                    return possible_body
        
        return content.strip()

    try:
        # 1. 提取邮件正文
        body = extract_email_body(raw_mail)
        
        # 2. HTML内容处理
        body = html_to_text(body)
        
        # 3. 文本清理
        # 3.1 处理URL
        body = re.sub(r'https?://\S+|www\.\S+', 'URL_PLACEHOLDER', body)
        
        # 3.2 处理数字序列
        body = re.sub(r'\d{5,}', 'NUM_PLACEHOLDER', body)
        body = re.sub(r'\d+\.\d+', 'NUM_PLACEHOLDER', body)  # 小数
        
        # 3.3 清理特殊字符，保留中英文、数字、基本标点
        body = re.sub(
            r'[^\u4e00-\u9fa5a-zA-Z0-9\s.,;:!?，。；：！？、-]|[\x00-\x1F\x7F-\x9F]',
            ' ',
            body
        )
        
        # 3.4 合并多余空白
        body = re.sub(r'\s+', ' ', body)
        
        return body.strip()
        
    except Exception as e:
        print(f"[错误] 邮件处理失败: {str(e)}")
        # 返回安全的默认值
        return ""