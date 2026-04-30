"""
主入口文件
提供命令行接口和交互式使用
"""

import argparse
import asyncio
import os
import sys
from pathlib import Path

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent))

from src.config import Config
from src.database import Database
from src.logger import setup_logger, get_logger
from src.orchestrator import Orchestrator
from src.analyzer import Analyzer
from src.report_generator import ReportGenerator

# 初始化日志
logger = setup_logger()


def parse_args():
    """解析命令行参数"""
    parser = argparse.ArgumentParser(
        description="基于Agent的多模型自动化评测与Prompt工程优化系统"
    )

    parser.add_argument(
        "--models", "-m",
        nargs="+",
        default=["gpt-4o", "claude", "deepseek"],
        help="要评测的模型列表"
    )

    parser.add_argument(
        "--tasks", "-t",
        nargs="+",
        choices=["code_generation", "math_reasoning", "text_summarization", "instruction_following", "logical_reasoning"],
        help="要评测的任务类别"
    )

    parser.add_argument(
        "--task-ids",
        nargs="+",
        help="指定任务ID列表"
    )

    parser.add_argument(
        "--config-dir",
        default="config",
        help="配置文件目录"
    )

    parser.add_argument(
        "--output-dir",
        default="reports",
        help="报表输出目录"
    )

    parser.add_argument(
        "--formats",
        nargs="+",
        choices=["html", "json", "csv"],
        default=["html", "json"],
        help="报表格式"
    )

    parser.add_argument(
        "--parallel",
        type=int,
        default=4,
        help="最大并行任务数"
    )

    parser.add_argument(
        "--clear-old",
        action="store_true",
        help="清理30天前的旧数据"
    )

    return parser.parse_args()


def print_banner():
    """打印横幅"""
    banner = """
╔══════════════════════════════════════════════════════════════════╗
║                                                                  ║
║     🤖 Multi-Model Evaluator - 多模型自动化评测系统               ║
║                                                                  ║
║     基于Agent的自动化评测流水线                                    ║
║     支持GPT-4o / Claude / DeepSeek / MiMo 等多模型对比            ║
║                                                                  ║
╚══════════════════════════════════════════════════════════════════╝
    """
    print(banner)


def print_config_info(args, config):
    """打印配置信息"""
    print("\n📋 评测配置:")
    print(f"   模型列表: {', '.join(args.models)}")
    if args.tasks:
        print(f"   任务类别: {', '.join(args.tasks)}")
    elif args.task_ids:
        print(f"   指定任务: {', '.join(args.task_ids)}")
    else:
        print(f"   任务类别: 全部")
    print(f"   报表格式: {', '.join(args.formats)}")
    print(f"   并行数量: {args.parallel}")


async def run_evaluation(args, config, db):
    """运行评测"""
    orchestrator = Orchestrator(config, db, max_parallel=args.parallel)

    # 定义进度回调
    def progress_callback(progress):
        logger.info(
            f"进度: {progress.completed_tasks}/{progress.total_tasks} "
            f"({progress.progress_percent:.1f}%) - "
            f"当前: {progress.current_model} / {progress.current_task}"
        )

    try:
        results = await orchestrator.run_evaluation(
            model_names=args.models,
            task_categories=args.tasks,
            task_ids=args.task_ids,
            progress_callback=progress_callback
        )
        return results
    finally:
        await orchestrator.close_agents()


def generate_reports(db, output_dir, formats):
    """生成报表"""
    analyzer = Analyzer(db)
    report_gen = ReportGenerator(db, analyzer, output_dir)

    print("\n📊 正在生成报表...")
    report_paths = report_gen.generate_all_reports(formats=formats)

    print("\n✅ 报表已生成:")
    for fmt, path in report_paths.items():
        print(f"   [{fmt.upper()}] {path}")

    return report_paths


async def main_async():
    """异步主函数"""
    args = parse_args()

    print_banner()

    # 检查API Keys
    config_dir = Path(__file__).parent / args.config_dir
    config = Config(str(config_dir))
    config.load()

    missing_keys = []
    for model_name in args.models:
        api_key = config.get_model_api_key(model_name)
        if not api_key:
            missing_keys.append(model_name)

    if missing_keys:
        print(f"\n⚠️  警告: 以下模型缺少API Key:")
        for name in missing_keys:
            model_cfg = config.get_model_config(name)
            env_var = model_cfg.get("api_key_env", f"{name.upper()}_API_KEY") if model_cfg else f"{name.upper()}_API_KEY"
            print(f"   - {name}: 请设置环境变量 {env_var}")
        print()

    # 初始化数据库
    db_path = Path(__file__).parent / config.get_setting("paths", "database", default="data/results.db")
    db = Database(str(db_path))

    # 清理旧数据
    if args.clear_old:
        print("\n🧹 正在清理旧数据...")
        deleted = db.clear_old_results(days=30)
        print(f"   已删除 {deleted} 条记录")

    print_config_info(args, config)

    # 运行评测
    print("\n🚀 开始评测...\n")
    results = await run_evaluation(args, config, db)

    # 打印结果摘要
    print("\n" + "="*60)
    print("📈 评测结果摘要")
    print("="*60)

    for model_name, model_results in results.items():
        total = len(model_results)
        success = sum(1 for r in model_results if r.quality_details.overall_score > 0)
        avg_quality = sum(r.quality_details.overall_score for r in model_results) / total if total > 0 else 0
        avg_latency = sum(r.latency_ms for r in model_results) / total if total > 0 else 0

        print(f"\n【{model_name}】")
        print(f"   调用次数: {total}")
        print(f"   成功率: {success}/{total} ({success/total*100:.1f}%)")
        print(f"   平均质量: {avg_quality:.1f}")
        print(f"   平均延迟: {avg_latency:.0f}ms")

    # 生成报表
    output_dir = Path(__file__).parent / args.output_dir
    report_paths = generate_reports(db, str(output_dir), args.formats)

    print("\n" + "="*60)
    print("🎉 评测完成!")
    print("="*60)

    # 返回报告路径供后续使用
    return report_paths


def main():
    """主入口"""
    try:
        report_paths = asyncio.run(main_async())
        return 0
    except KeyboardInterrupt:
        print("\n\n⚠️  用户中断评测")
        return 130
    except Exception as e:
        logger.exception(f"评测失败: {str(e)}")
        print(f"\n❌ 评测失败: {str(e)}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
