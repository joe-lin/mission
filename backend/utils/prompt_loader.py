
import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent))

# from utils.config_handler import prompts_conf
from utils.path_tool import get_abs_path
from utils.logger_handler import logger
from settings import rag_summarize_prompt_path, product_expert_prompt \
    , data_analyst_prompt, senior_engineer_prompt, senior_counsel_prompt \
    , senior_reviewer_prompt, ui_designer_prompt, researcher_prompt



#产品经理提示词
def load_product_expert_prompt():
    try:
        product_expert = get_abs_path(product_expert_prompt)
    except KeyError as e:
        logger.error(f"[load_product_expert_prompt]在配置项中没有product_expert_prompt配置项")
        raise e

    try:
        return open(product_expert, "r", encoding="utf-8").read()
    except Exception as e:
        logger.error(f"[load_product_expert_prompt]解析报告生成提示词出错，{str(e)}")
        raise e

#数据分析提示词    
def load_data_analyst_prompt():
    try:
        data_analyst = get_abs_path(data_analyst_prompt)
    except KeyError as e:
        logger.error(f"[load_data_analyst_prompt]在settings配置项中没有 data_analyst_prompt 配置项")
        raise e

    try:
        return open(data_analyst,"r",encoding="utf-8").read()
    except Exception as e:
        logger.error(f"[load_data_analyst_prompt]解析系统提示词出错，{str(e)}")
        raise e

#研发工程师提示词
def load_senior_engineer_prompt():
    try:
        senior_engineer = get_abs_path(senior_engineer_prompt)
    except KeyError as e:
        logger.error(f"[load_senior_engineer_prompt]在settings配置项中没有 senior_engineer_prompt 配置项")
        raise e

    try:
        return open(senior_engineer,"r",encoding="utf-8").read()
    except Exception as e:
        logger.error(f"[load_senior_engineer_prompt]解析系统提示词出错，{str(e)}")
        raise e

#高级法务提示词
def load_senior_counsel_prompt():
    try:
        senior_counsel = get_abs_path(senior_counsel_prompt)
    except KeyError as e:
        logger.error(f"[load_senior_counsel_prompt]在settings配置项中没有 senior_counsel_prompt 配置项")
        raise e

    try:
        return open(senior_counsel,"r",encoding="utf-8").read()
    except Exception as e:
        logger.error(f"[load_senior_counsel_prompt]解析系统提示词出错，{str(e)}")
        raise e

#高级评审员提示词
def load_senior_reviewer_prompt():
    try:
        senior_reviewer = get_abs_path(senior_reviewer_prompt)
    except KeyError as e:
        logger.error(f"[load_senior_counsel_prompt]在settings配置项中没有 senior_reviewer_prompt 配置项")
        raise e

    try:
        return open(senior_reviewer,"r",encoding="utf-8").read()
    except Exception as e:
        logger.error(f"[load_senior_reviewer_prompt]解析系统提示词出错，{str(e)}")
        raise e

#UI设计师提示词
def load_ui_designer_prompt():
    try:
        ui_designer = get_abs_path(ui_designer_prompt)
    except KeyError as e:
        logger.error(f"[load_ui_designer_prompt]在settings配置项中没有 ui_designer_prompt 配置项")
        raise e

    try:
        return open(ui_designer,"r",encoding="utf-8").read()
    except Exception as e:
        logger.error(f"[load_ui_designer_prompt]解析系统提示词出错，{str(e)}")
        raise e

# RAG提示词
def load_rag_prompts():
    try:
        rag_prompt_path = get_abs_path(rag_summarize_prompt_path)
    except KeyError as e:
        logger.error(f"[load_rag_prompts]在settings配置项中没有 rag_summarize_prompt_path 配置项")
        raise e

    try:
        return open(rag_prompt_path, "r", encoding="utf-8").read()
    except Exception as e:
        logger.error(f"[load_rag_prompts]解析RAG提示词出错，{str(e)}")
        raise e


#产品经理提示词
def load_researcher_prompt():
    try:
        researcher = get_abs_path(researcher_prompt)
    except KeyError as e:
        logger.error(f"[load_researcher_prompt]在配置项中没有 researcher_prompt 配置项")
        raise e

    try:
        return open(researcher, "r", encoding="utf-8").read()
    except Exception as e:
        logger.error(f"[load_researcher_prompt]解析报告生成提示词出错，{str(e)}")
        raise e



if __name__=='__main__':
    print(load_researcher_prompt())

    