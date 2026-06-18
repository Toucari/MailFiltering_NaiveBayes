# #主程序
import mail_identification
import argparse

parser = argparse.ArgumentParser(description='示例脚本')

if __name__ == '__main__':
    parser.add_argument('--content', type=str, default="", help='待检测内容')
    args = parser.parse_args()
    # 0=正常，1=垃圾
    mail_identification.BayesTest(args.content)