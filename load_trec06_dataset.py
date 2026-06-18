# 加载TREC06数据集
import os
import chardet
import logging
import multiprocessing as mp
from concurrent.futures import ProcessPoolExecutor
import pickle
import time
from tqdm import tqdm

# 配置日志
logging.basicConfig(
    filename='data_processing.log',
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# 缓存配置
CACHE_DIR = './Data/cache'
CACHE_FILE = os.path.join(CACHE_DIR, 'trec06_cache.pkl')
CHUNK_SIZE = 1000  # 每个进程处理的文件数

def ensure_cache_dir():
    """确保缓存目录存在"""
    os.makedirs(CACHE_DIR, exist_ok=True)

def load_cache():
    """加载缓存数据"""
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, 'rb') as f:
                cache_data = pickle.load(f)
            logger.info(f"已从缓存加载 {len(cache_data['content'])} 条记录")
            return cache_data
        except Exception as e:
            logger.error(f"加载缓存失败: {str(e)}")
    return None

def save_cache(data):
    """保存数据到缓存"""
    ensure_cache_dir()
    try:
        with open(CACHE_FILE, 'wb') as f:
            pickle.dump(data, f)
        logger.info(f"已缓存 {len(data['content'])} 条记录")
    except Exception as e:
        logger.error(f"保存缓存失败: {str(e)}")

def parse_trec06_path(dataset_path):
    """
    解析TREC06数据集路径
    
    Args:
        dataset_path (str): 数据集路径
        
    Returns:
        list: (label, path)元组列表
    """
    index_path = os.path.join(dataset_path, 'full', 'index')
    data_root = os.path.join(dataset_path, 'data')
    
    entries = []
    try:
        with open(index_path, 'r', encoding='utf-8') as f:
            for line in f:
                try:
                    label, rel_path = line.strip().split()
                    # 转换路径格式：../../data/000/000 -> data/000/000
                    rel_path = rel_path.split('/')[2:]  # 去除开头的..和..
                    abs_path = os.path.join(data_root, *rel_path)
                    if os.path.exists(abs_path):  # 只添加存在的文件
                        entries.append((label, abs_path))
                except ValueError:
                    continue  # 跳过格式错误的行
    except Exception as e:
        logger.error(f"解析索引文件失败: {str(e)}")
        return []
        
    return entries

def safe_decode(byte_content):
    """
    多层编码检测与解码
    
    Args:
        byte_content (bytes): 二进制内容
        
    Returns:
        str: 解码后的文本
    """
    # 优先尝试的编码列表
    encodings_to_try = ['utf-8', 'gb18030', 'big5', 'latin1']
    
    # 使用chardet检测编码
    if len(byte_content) > 0:  # 只对非空内容进行检测
        detected = chardet.detect(byte_content)
        if detected['confidence'] > 0.7:
            encodings_to_try.insert(0, detected['encoding'])
    
    # 尝试不同的编码
    for enc in encodings_to_try:
        try:
            return byte_content.decode(enc, errors='replace')
        except (UnicodeDecodeError, LookupError):
            continue
            
    # 如果所有尝试都失败，使用utf-8并忽略错误
    return byte_content.decode('utf-8', errors='ignore')

def process_file_chunk(chunk):
    """
    处理文件块
    
    Args:
        chunk (list): (label, path)元组列表
        
    Returns:
        tuple: (contents, types)元组
    """
    contents = []
    types = []
    
    for label, path in chunk:
        try:
            with open(path, 'rb') as f:
                content = f.read()
                
            # 过滤空文件
            if len(content) < 10:
                continue
                
            # 解码内容
            text = safe_decode(content)
            
            # 添加到结果列表
            contents.append(text)
            types.append(1 if label.lower() == 'spam' else 0)
            
        except Exception as e:
            logger.error(f"处理文件失败 {path}: {str(e)}")
            continue
            
    return contents, types

def load_trec06_file(datasets=('trec06c', 'trec06p')):
    """
    加载合并后的数据集
    
    Args:
        datasets (tuple): 要加载的数据集名称
        
    Returns:
        dict: 包含'content'和'type'键的数据字典
    """
    # 检查缓存
    cached_data = load_cache()
    if cached_data:
        return cached_data
        
    all_data = {'content': [], 'type': []}
    total_count = 0
    error_count = 0
    
    start_time = time.time()
    
    for dataset in datasets:
        dataset_path = os.path.join('./DataSet', dataset)
        entries = parse_trec06_path(dataset_path)
        
        if not entries:
            logger.warning(f"数据集 {dataset} 没有找到有效条目")
            continue
            
        logger.info(f"数据集 {dataset} 的索引文件包含 {len(entries)} 条原始记录")
        print(f"[预处理] 数据集 {dataset} 的索引文件包含 {len(entries)} 条原始记录")
        
        # 将条目分成块
        chunks = [entries[i:i + CHUNK_SIZE] for i in range(0, len(entries), CHUNK_SIZE)]
        
        # 创建进度条
        pbar = tqdm(total=len(entries), desc=f"加载 {dataset}")
        
        # 使用进程池并行处理
        with ProcessPoolExecutor(max_workers=mp.cpu_count()) as executor:
            futures = [executor.submit(process_file_chunk, chunk) for chunk in chunks]
            
            # 收集结果
            for future in futures:
                try:
                    contents, types = future.result()
                    all_data['content'].extend(contents)
                    all_data['type'].extend(types)
                    total_count += len(contents)
                    pbar.update(CHUNK_SIZE)
                except Exception as e:
                    logger.error(f"处理数据块失败: {str(e)}")
                    error_count += 1
                    
        pbar.close()
    
    # 记录处理时间
    process_time = time.time() - start_time
    logger.info(f"数据加载耗时: {process_time:.2f}秒")
    print(f"[预处理] 总计加载邮件: {total_count}, 失败数: {error_count}")
    print(f"[预处理] 数据加载耗时: {process_time:.2f}秒")
    
    # 保存到缓存
    if total_count > 0:
        save_cache(all_data)
    
    return all_data

if __name__ == '__main__':
    # 测试代码
    data = load_trec06_file()
    print(f"加载完成，共 {len(data['content'])} 条记录")