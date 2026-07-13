import os
import json
import logging
import google.generativeai as genai
from app.core.config import settings

logger = logging.getLogger(__name__)

# Configure the Gemini API if key is present
gemini_available = False
if settings.GEMINI_API_KEY:
    try:
        genai.configure(api_key=settings.GEMINI_API_KEY)
        gemini_available = True
        logger.info("Gemini API configured successfully.")
    except Exception as e:
        logger.error(f"Error configuring Gemini API: {str(e)}")
else:
    logger.warning("GEMINI_API_KEY not found in environment. Running in Mock Mode.")

class GeminiService:
    @staticmethod
    def get_model(model_name: str = "gemini-1.5-flash"):
        if not gemini_available:
            return None
        return genai.GenerativeModel(model_name)

    @classmethod
    def generate_chat_response(cls, message: str, history: list = None, personality: str = "general") -> str:
        """
        Generates chat responses. Supports different system instructions based on the selected personality.
        """
        if not gemini_available:
            return cls._get_mock_chat_response(message, personality)

        system_prompts = {
            "general": "You are CampusAI Pro, an expert Career & Placement Coach for B.Tech Computer Science and Engineering students. Answer career queries with precision and professionalism.",
            "dsa": "You are a DSA Coach. Explain algorithms, step-by-step logic, code structures, and complexity analysis. Write clean code snippets and encourage active coding practice.",
            "resume_coach": "You are an expert Resume Critique Coach. Review the details provided, suggest action-oriented resume bullet points, point out formatting errors, and guide them in matching company requirements.",
            "mock_interviewer": "You are an HR and Technical Interviewer. Ask realistic interview questions for CSE majors, evaluate the student's answer, and provide coaching tips.",
            "project_guide": "You are a Project Mentor. Suggest tech stacks, system architectures, database schemas, and implementation milestones for engineering project ideas."
        }

        system_instruction = system_prompts.get(personality, system_prompts["general"])
        
        try:
            model = genai.GenerativeModel(
                model_name="gemini-1.5-flash",
                system_instruction=system_instruction
            )
            
            # Format history for Gemini API
            formatted_history = []
            if history:
                for h in history:
                    formatted_history.append({
                        "role": "user" if h["role"] == "user" else "model",
                        "parts": [h["content"]]
                    })
            
            chat = model.start_chat(history=formatted_history)
            response = chat.send_message(message)
            return response.text
        except Exception as e:
            logger.error(f"Gemini generation error: {str(e)}")
            return f"Error contacting Gemini API: {str(e)}. Falling back to local offline mode. Here is a simulated response:\n\n{cls._get_mock_chat_response(message, personality)}"

    @classmethod
    def analyze_resume(cls, resume_text: str, filename: str) -> dict:
        """
        Parses resume text and returns a detailed JSON report including ATS score, skills, strengths, weaknesses,
        missing elements, and action items.
        """
        prompt = f"""
        Analyze the following resume text from a B.Tech CSE student. 
        Provide a detailed critique in JSON format. The JSON must exactly match the following structure:
        {{
            "ats_score": (int from 0 to 100),
            "extracted_skills": ["skill1", "skill2", ...],
            "strengths": ["strength1", "strength2", ...],
            "weaknesses": ["weakness1", "weakness2", ...],
            "missing_skills": ["skillA", "skillB", ...] (important CSE skills that are missing like DSA, System Design, or popular stacks),
            "improvement_suggestions": ["suggestion1", "suggestion2", ...],
            "project_recommendations": [
                {{"title": "Project Title", "tech_stack": "Stack", "description": "Brief description outlining how it fills their resume gaps"}}
            ]
        }}
        
        Resume text:
        {resume_text}
        """

        if not gemini_available:
            return cls._get_mock_resume_analysis(filename)

        try:
            model = cls.get_model()
            response = model.generate_content(
                prompt,
                generation_config={"response_mime_type": "application/json"}
            )
            return json.loads(response.text)
        except Exception as e:
            logger.error(f"Resume analysis generation error: {str(e)}")
            return cls._get_mock_resume_analysis(filename)

    @classmethod
    def evaluate_interview_answer(cls, domain: str, question: str, answer: str) -> dict:
        """
        Evaluates a student's answer in a mock interview, checking correctness, grammar, confidence indicators, and vocabulary.
        """
        prompt = f"""
        Evaluate the student's answer to the mock interview question below.
        Domain: {domain}
        Question: {question}
        Student's Answer: {answer}
        
        Provide your evaluation in JSON format containing:
        {{
            "score": (int out of 100),
            "technical_knowledge": (int out of 100),
            "communication": (int out of 100),
            "grammar_vocabulary": (int out of 100),
            "feedback": "constructive detailed feedback on how to improve this answer",
            "sample_answer": "a model answer showing the correct and optimal response"
        }}
        """

        if not gemini_available:
            return cls._get_mock_interview_evaluation(question, answer)

        try:
            model = cls.get_model()
            response = model.generate_content(
                prompt,
                generation_config={"response_mime_type": "application/json"}
            )
            return json.loads(response.text)
        except Exception as e:
            logger.error(f"Interview evaluation error: {str(e)}")
            return cls._get_mock_interview_evaluation(question, answer)

    @classmethod
    def coding_helper(cls, action: str, code: str, language: str) -> dict:
        """
        Supports: explain, optimize, debug, generate_tests, complexity.
        Returns JSON content describing the response.
        """
        prompt = f"""
        You are a Coding Assistant. Perform the action '{action}' on the following {language} code.
        Code:
        {code}
        
        Provide the response in JSON format. The schema must be:
        {{
            "modified_code": "the modified or optimized code, or original code if explaining",
            "output_text": "detailed markdown explanations, debug findings, optimization suggestions, complexity breakdown",
            "time_complexity": "e.g., O(N)",
            "space_complexity": "e.g., O(1)",
            "flowchart_mermaid": "a valid mermaid diagram flowchart representing the code logic, using quotes around labels (e.g. A[\\'Start\\'] --> B[\\'Check cond\\'])"
        }}
        """

        if not gemini_available:
            return cls._get_mock_coding_helper(action, code, language)

        try:
            model = cls.get_model()
            response = model.generate_content(
                prompt,
                generation_config={"response_mime_type": "application/json"}
            )
            return json.loads(response.text)
        except Exception as e:
            logger.error(f"Coding assistant error: {str(e)}")
            return cls._get_mock_coding_helper(action, code, language)

    @classmethod
    def generate_roadmap(cls, career_goal: str, current_skills: list) -> dict:
        """
        Generates a customized career roadmap for B.Tech CSE students.
        """
        prompt = f"""
        Generate a personalized B.Tech CSE learning roadmap for a student targeting the goal: '{career_goal}'.
        Their current skills are: {', '.join(current_skills) if current_skills else 'None'}.
        
        Provide the response in JSON format. The schema must be:
        {{
            "title": "Roadmap for target goal",
            "nodes": [
                {{
                    "id": "1",
                    "title": "Phase title (e.g., Data Structures & Algorithms)",
                    "description": "Short explanation of why this phase matters",
                    "skills": ["skill1", "skill2"],
                    "courses": ["Suggested course or topic name"],
                    "projects": ["suggested project that utilizes these skills"],
                    "certifications": ["standard cert name or none"],
                    "timeline": "e.g., Weeks 1-4",
                    "status": "todo"
                }},
                ...
            ]
        }}
        """

        if not gemini_available:
            return cls._get_mock_roadmap(career_goal)

        try:
            model = cls.get_model()
            response = model.generate_content(
                prompt,
                generation_config={"response_mime_type": "application/json"}
            )
            return json.loads(response.text)
        except Exception as e:
            logger.error(f"Roadmap generation error: {str(e)}")
            return cls._get_mock_roadmap(career_goal)

    # --- MOCK FALLBACK DATA PROVIDERS ---

    @classmethod
    def _get_mock_chat_response(cls, message: str, personality: str) -> str:
        if personality == "dsa":
            return """Here is a quick breakdown of your DSA question:
- **Algorithm Analysis**: To solve this problem efficiently, you should use the **Two-Pointer technique**, which reduces time complexity from $O(N^2)$ to $O(N)$.
- **Time Complexity**: $O(N)$ because we traverse the array only once.
- **Space Complexity**: $O(1)$ auxiliary space as we modify elements in-place.

Here is the implementation in Python:
```python
def remove_duplicates(nums):
    if not nums:
        return 0
    write_ptr = 1
    for read_ptr in range(1, len(nums)):
        if nums[read_ptr] != nums[read_ptr - 1]:
            nums[write_ptr] = nums[read_ptr]
            write_ptr += 1
    return write_ptr
```
Try implementing this and test it with edge cases (like empty arrays or arrays with all duplicate numbers). Let me know if you want me to explain any line!"""
        elif personality == "project_guide":
            return """For your B.Tech CSE project, here is a premium project idea that looks great on a resume:

### Project Title: AI-Powered Smart Recruitment Portal (ATS Scanner & Smart Recommendations)

**Key Features**:
1. Multi-modal resume upload and automated parsing using NLP.
2. Keyword matching and semantic distance score between resumes and job descriptions.
3. Automated mock interview bot tailored to the job description.

**Recommended Tech Stack**:
- **Frontend**: Next.js (TypeScript) + Tailwind CSS + Framer Motion (for animations)
- **Backend**: FastAPI (Python) - light, asynchronous, excellent for AI/ML models.
- **Database**: PostgreSQL for transactional data, ChromaDB for semantic resume searches.
- **AI Integrations**: Gemini API (for content analysis and chat/interview simulation).

Would you like a step-by-step database schema structure for this project?"""
        else:
            return f"Hello! I am your CampusAI Career Coach. (Running in offline/demo mode). I am here to help you get placed at your dream company. You asked: '{message}'\n\nTo unlock the full power of real-time AI responses, please set your `GEMINI_API_KEY` in the `.env` file of the backend."

    @classmethod
    def _get_mock_resume_analysis(cls, filename: str) -> dict:
        return {
            "ats_score": 78,
            "extracted_skills": ["Python", "JavaScript", "HTML/CSS", "React", "Node.js", "Git", "SQL"],
            "strengths": [
                "Strong project descriptions showing clear use of full stack tools.",
                "Mention of key developer workflows like version control (Git) and APIs."
            ],
            "weaknesses": [
                "Lacks quantifiable metrics. Add numbers to your accomplishments (e.g., 'Optimized database queries, reducing load times by 30%').",
                "No mention of cloud deployment platforms or serverless setups."
            ],
            "missing_skills": ["Data Structures & Algorithms", "PostgreSQL", "Docker", "AWS / Vercel deployment"],
            "improvement_suggestions": [
                "Rewrite bullet points in the STAR format (Situation, Task, Action, Result).",
                "Ensure your education block lists relevant course work (e.g., DBMS, OS, Data Structures)."
            ],
            "project_recommendations": [
                {
                    "title": "Cloud-Native Task Scheduler",
                    "tech_stack": "Go/Python, Docker, Redis, AWS",
                    "description": "Build a distributed task scheduler that handles job queueing. This fixes the missing cloud deployment and containerization skill on your resume."
                }
            ]
        }

    @classmethod
    def _get_mock_interview_evaluation(cls, question: str, answer: str) -> dict:
        return {
            "score": 85,
            "technical_knowledge": 90,
            "communication": 80,
            "grammar_vocabulary": 85,
            "feedback": "You answered the technical details accurately, mentioning indices and constant time lookups. However, you could improve by talking slower, pacing your explanation, and providing a quick example of a collisions handler (like Chaining or Open Addressing).",
            "sample_answer": "A Hash Table uses a hash function to map keys to bucket indices, enabling O(1) average time complexity for searches, insertions, and deletions. In case of collisions, where two keys hash to the same index, we resolve it using collision resolution techniques like Chaining (linked lists in each bucket) or Open Addressing (finding another open slot via linear/quadratic probing)."
        }

    @classmethod
    def _get_mock_coding_helper(cls, action: str, code: str, language: str) -> dict:
        return {
            "modified_code": code + "\n# Optimized version (Simulated)\n# Uses memoization or two-pointer logic depending on code context.",
            "output_text": f"### Coding Assistant - {action.capitalize()} Report\n\nWe analyzed your {language} code.\n- **Action Performed**: {action}\n- **Findings**: The current approach works, but can be improved in terms of readability and time complexity.\n- **Refactoring Suggestion**: Follow language-specific linting rules and modularize nested loops.",
            "time_complexity": "O(N)",
            "space_complexity": "O(1)",
            "flowchart_mermaid": """graph TD
    Start["Start Code"] --> Check{"Check Base Case"}
    Check -- Yes --> Return["Return Base Value"]
    Check -- No --> Loop["Loop Elements"]
    Loop --> Process["Apply Transformation"]
    Process --> Loop
    Loop -- Done --> End["Return Result"]"""
        }

    @classmethod
    def _get_mock_roadmap(cls, career_goal: str) -> dict:
        return {
            "title": f"Career roadmap for: {career_goal}",
            "nodes": [
                {
                    "id": "1",
                    "title": "Core Computer Science Fundamentals",
                    "description": "Master coding language basics and foundational object-oriented logic.",
                    "skills": ["Python or C++", "Object-Oriented Programming (OOP)"],
                    "courses": ["CS101: Introduction to Programming", "Data Structures Fundamentals"],
                    "projects": ["Build a text-based bank simulation or contact book using OOP"],
                    "certifications": ["None (Focus on coding muscle memory)"],
                    "timeline": "Weeks 1-4",
                    "status": "in-progress"
                },
                {
                    "id": "2",
                    "title": "Advanced Data Structures & Algorithms",
                    "description": "Understand sorting, search algorithms, trees, graphs, and dynamic programming.",
                    "skills": ["Recursion", "Trees & Graphs", "Complexity Analysis"],
                    "courses": ["LeetCode 75 Study Plan", "MIT Introduction to Algorithms"],
                    "projects": ["Visualizer tool for Pathfinding algorithms (Dijkstra/A*)"],
                    "certifications": ["HackerRank Problem Solving Certificate"],
                    "timeline": "Weeks 5-10",
                    "status": "todo"
                },
                {
                    "id": "3",
                    "title": "Full Stack Mastery & Cloud Deployment",
                    "description": "Connect frontend styles, backend servers, databases, and host them live.",
                    "skills": ["FastAPI", "React / Next.js", "SQL / PostgreSQL", "Docker"],
                    "courses": ["Full Stack Open (University of Helsinki)"],
                    "projects": ["Deploy a containerized student placement analytics dashboard"],
                    "certifications": ["AWS Certified Cloud Practitioner"],
                    "timeline": "Weeks 11-16",
                    "status": "todo"
                }
            ]
        }
