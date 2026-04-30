#!/usr/bin/env python3
"""
评测启动脚本
提供更简洁的命令行接口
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

logger = get_logger(__name__)


def main():
    """主函数"""
    parser = argparse.ArgumentParser(description="多模型评测流水线")

    # 模型选择
    parser.add_argument(
        "--models", "-m",
        nargs="+",
        default=["gpt-4o", "claude", "deepseek", "mimo"],
        help="评测的模型列表"
    )

    # 任务选择
    parser.add_argument(
        "--tasks", "-t",
        nargs="+",
        choices=["code_generation", "math_reasoning", "text_summarization",
                 "instruction_following", "logical_reasoning"],
        help="评测的任务类别"
    )

    # 报表格式
    parser.add_argument(
        "--format", "-f",
        nargs="+",
        choices=["html", "json", "csv"],
        default=["html"],
        dest="formats",
        help="报表输出格式"
    )

    # 并行数
    parser.add_argument(
        "--parallel", "-p",
        type=int,
        default=4,
        help="并行评测数量"
    )

    args = parser.parse_args()

    # 初始化
    project_dir = Path(__file__).parent
    config = Config(str(project_dir / "config"))
    config.load()

    db = Database(str(project_dir / "data/results.db"))

    print("="*60)
    print("多模型自动化评测系统")
    print("="*60)
    print(f"模型: {', '.join(args.models)}")
    print(f"任务: {', '.join(args.tasks) if args.tasks else '全部'}")
    print(f"格式: {', '.join(args.formats)}")
    print("="*60)

    async def run():
        orchestrator = Orchestrator(config, db, max_parallel=args.parallel)
        try:
            await orchestrator.run_evaluation(
                model_names=args.models,
                task_categories=args.tasks
            )
        finally:
            await orchestrator.close_agents()

    # 运行
    asyncio.run(run())

    # 生成报表
    analyzer = Analyzer(db)
    report_gen = ReportGenerator(db, analyzer, str(project_dir / "reports"))
    paths = report_gen.generate_all_reports(args.formats)

    print("\n报表已生成:")
    for fmt, path in paths.items():
        print(f"  {fmt}: {path}")


if __name__ == "__main__":
    # 设置日志
    setup_logger(
        log_dir="logs",
        log_level="INFO"
    )

    main()
