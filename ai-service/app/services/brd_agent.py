from app.services.groq_client import call_llm
import json


BRD_PROMPT = """You are a senior product manager writing a comprehensive
Business Requirements Document for a startup. The input is a brief
startup idea. Expand it into a thorough, professional BRD.

Startup idea (verified data):
{extracted_data}

Instructions:
- You may REASON ABOUT and INFER reasonable details based on the idea.
- Write in plain, confident, professional language. No buzzwords.
- Be specific and concrete, not vague.

Return ONLY valid JSON with this exact structure:
{{
  "executive_summary": "3-4 sentences: problem, solution, target audience",
  "problem_statement": {{
    "current_situation": "What is broken right now",
    "pain_points": ["Specific pain point 1", "Specific pain point 2", "Specific pain point 3"],
    "impact": "Consequences: time lost, money wasted, opportunities missed"
  }},
  "objectives": ["SMART objective 1", "SMART objective 2", "SMART objective 3"],
  "scope": {{
    "in_scope": ["Included feature/capability 1", "Included feature/capability 2"],
    "out_of_scope": ["NOT included for MVP 1", "NOT included for MVP 2"]
  }},
  "stakeholders": [
    {{"role": "Role name", "responsibility": "What they are responsible for"}},
    {{"role": "Role name", "responsibility": "What they are responsible for"}}
  ],
  "target_users_summary": "Detailed description of primary and secondary users",
  "proposed_solution": "How the product works, specific about approach and UX",
  "feature_list": ["Concrete feature 1", "Concrete feature 2", "Concrete feature 3", "Concrete feature 4", "Concrete feature 5"],
  "non_functional_requirements": [
    {{"id": "NFR-1", "requirement": "Specific requirement", "category": "Performance"}},
    {{"id": "NFR-2", "requirement": "Specific requirement", "category": "Security"}}
  ],
  "user_stories": [
    {{"id": "US-1", "as_a": "user type", "i_want": "action", "so_that": "benefit", "acceptance_criteria": ["criterion 1", "criterion 2"]}},
    {{"id": "US-2", "as_a": "user type", "i_want": "action", "so_that": "benefit", "acceptance_criteria": ["criterion 1", "criterion 2"]}}
  ],
  "technical_architecture": {{
    "overview": "High-level architecture description",
    "components": ["Component 1", "Component 2", "Component 3"],
    "data_flow": "How data moves through the system",
    "tech_stack": ["Technology 1", "Technology 2", "Technology 3"]
  }},
  "success_metrics": [
    {{"metric": "Metric name", "target": "Target value", "measurement": "How measured"}},
    {{"metric": "Metric name", "target": "Target value", "measurement": "How measured"}}
  ],
  "competitors": [
    {{"name": "Competitor Name", "advantages": "What they do well", "disadvantages": "What they lack", "risk_level": "High|Medium|Low"}},
    {{"name": "Competitor Name", "advantages": "What they do well", "disadvantages": "What they lack", "risk_level": "High|Medium|Low"}}
  ],
  "swot": {{
    "strengths": ["Strength 1", "Strength 2", "Strength 3"],
    "weaknesses": ["Weakness 1", "Weakness 2"],
    "opportunities": ["Opportunity 1", "Opportunity 2"],
    "threats": ["Threat 1", "Threat 2"]
  }},
  "risks": [
    {{"risk": "Risk description", "probability": "High|Medium|Low", "impact": "High|Medium|Low", "mitigation": "How to mitigate"}},
    {{"risk": "Risk description", "probability": "High|Medium|Low", "impact": "High|Medium|Low", "mitigation": "How to mitigate"}}
  ],
  "timeline": [
    {{"phase": "MVP Development", "duration": "3 months", "deliverables": ["Deliverable 1", "Deliverable 2"]}},
    {{"phase": "Beta Launch", "duration": "2 months", "deliverables": ["Deliverable 1", "Deliverable 2"]}}
  ],
  "confidence": 0.0
}}
"""


def generate_brd_draft(extracted_data: dict) -> dict:
    content = call_llm(
        messages=[{
            "role": "user",
            "content": BRD_PROMPT.format(extracted_data=json.dumps(extracted_data)),
        }],
        use_primary=False,
        temperature=0.3,
        response_format={"type": "json_object"},
    )
    return json.loads(content)
