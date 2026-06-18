# 邮件清洗流程说明

## 核心处理步骤
1. **正文提取**  
   - 通过MIME类型分割（Content-Type: text/plain/html）定位正文
   - 使用正则表达式`(\n{2,}|\r\n{2,})`检测邮件头尾分隔符

2. **HTML过滤**  
   - 使用BeautifulSoup解析器提取<p>/<div>/<article>标签内容
   - 自动移除script/style等不可见元素，保留换行符格式

3. **特殊字符清理**  
   - 正则表达式`[^\u4e00-\u9fa5a-zA-Z0-9\s.,;:!?-]`过滤控制字符
   - 合并连续空格为单个空格

4. **占位符替换**  
   - URL替换：`http\S+ → URL_PLACEHOLDER`
   - 长数字替换：`\d{5,} → NUM_PLACEHOLDER`

## 异常处理机制
- **空内容过滤**：连续两次清洗后内容长度<1时自动丢弃
- **HTML解析失败**：保留原始HTML内容继续后续处理
- **文件保存异常**：
  1. 使用临时文件`_temp.xlsx`进行写入
  2. 失败时自动回滚并保存原始数据到error_content.txt

## 多语言支持
- 自动检测中英文（汉字比例>30%判定为中文）
- 中文使用jieba分词，英文使用NLTK分词
- 停用词库包含中英文版本（stopwords.txt/stopwords_en.txt）