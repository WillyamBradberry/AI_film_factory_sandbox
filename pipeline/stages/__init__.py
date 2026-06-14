"""
Pipeline stages — modular steps of the AI Film Factory pipeline.

Each stage is a standalone function that receives its required data,
performs one logical step, and returns the result for the next stage.

Usage:
    from pipeline.stages.stage_analysis import run_stage_analysis
    from pipeline.stages.stage_render import run_stage_render
"""