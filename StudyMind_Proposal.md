---
bibliography: references.bib
suppress-bibliography: true
documentclass: article
fontsize: 10pt
linestretch: 1.0
geometry: top=0.5in, bottom=0.8in, left=0.8in, right=0.8in
numbersections: true
---
\begin{center}
{\LARGE \textbf{StudyMind: Project Proposal}}\\[0.8em]
{\large DevOps and Large Language Models}\\[0.2em]
{\large Lucerne University of Applied Sciences and Arts}\\[0.4em]
{\normalsize \textbf{Authors:} Gao Dongyuan, Girardin Robin, Haile Semrawit, Kohler Andrin}\\[0.2em]
{\normalsize \textbf{Date:} 24 April 2026}
\end{center}

# Introduction 

## Motivation

Postgraduate students face a distinct set of learning challenges: balancing coursework with professional or personal 
commitments, returning to formal education after a break, or transitioning into an unfamiliar discipline. 
While learning material is more accessible than ever, research consistently shows that popular study habits such as re-reading,
highlighting, and summarizing are low-utility strategies that produce surface-level processing and weak long-term 
retention [@dunloskyImprovingStudentsLearning2013].  In contrast, strategies such as active recall, spaced repetition, concept mapping 
and elaborative teaching , where students engage with material actively rather than passively, have demonstrated 
long-term retention outcomes [@CherryHowLearnMore]. 

Recent advances in large language models (LLMs) and multi-agent architectures create an opportunity to addressing 
the problem of ineffective learning at the individual level [@cordova-esparzaAIPoweredEducationalAgents2025]. 
Multi-agent frameworks such as GenMentor demonstrate that LLM pipelines can drive goal-oriented, personalized learning experiences [@wangLLMpoweredMultiagentFramework2025]. 
Building on this opportunity,we propose StudyMind as an MVP multi-agent study companion designed specifically for 
postgraduate students. 


# Problem Statement

The core problem StudyMind addresses can be decomposed into three sub-problems:

- Passive studying: students default to low-retention techniques.
- Fragmented materials: lecture notes, past exams, and syllabi exist in isolation rather than as an integrated knowledge base.
- Lack of personalized feedback: generic study tools cannot identify and reprioritise individual weak areas in real time

# Proposed Solution

In this project, we propose StudyMind, an MVP for an AI-powered multi-agent study companion tailored to 
postgraduate students. StudyMind proposes a multi-agent architecture consisting of five specialize agents, whereby lean 
exam-focused summaries are generated and students actively engage with the material through self-explanation sessions,
flashcard recall, spaced practices (multiple-choice questions (MCQ), tricky exam-style questions) and exam-format tests.

# Multi-Agent Architecture

StudyMind adopts the agentic LLM harness pattern introduced in this course, with a central Orchestrator coordinating 
five specialized agents. This architecture allows for independent scaling, testability, 
and clear DevOps boundaries for deployment and monitoring.

Agent Roles:

- Orchestrator: receives student requests via FastAPI, routes to appropriate sub-agents, and streams structured responses to the chatbot UI from the React library [@FastAPI],[@React].
- Analyzer: ingests uploaded PDFs (lecture notes, past exams, syllabi) using a RAG pipeline to extract core concepts and weight content by exam relevance.
- Generator: produces a lean, exam-focused summary that serves as the shared knowledge base for all active study modes.
- Scheduler: tracks exam dates and recall performance, optimizing review timing using spaced repetition principles.
- Progress Tracker: monitors session outcomes and recall scores, flagging weak areas to the Orchestrator for reprioritization.
- Deployer / Monitor (DevOps layer): manages containerized deployment and handles logging, health checks, and automatic restarts.


![System Architecture](System%20Architecture.png)


# Implementation plan

All agents are planned to run on a locally hosted Qwen 3 30B Instruct model via LLaMA.cpp, 
with a React-based dashboard and FastAPI backend and containerized. Dependencies are managed via Conda
using a reproducible environment.yaml [@Qwen330BA3BInstruct2507HuggingFace].

This project follows a staged design approach, where the initial phase prioritizes the core workflow and system
architecture. At the same time, the architecture will be developed with scalability in mind, allowing optional
features such as the Scheduler and Progress Tracker to be integrated later, as illustrated in Figure 1.

# Evaluation plan 

The MVP will be assessed across four dimensions:

- Functionality: does the pipeline work end to end?
- Utility: does the generated content and study modes actually help student prepare for exams?
- Usability: is the interface easy to use?
- Analysis: how well does the system perform locally, including response speed and RAG retrieval accuracy?

# Limitations and Risks

Generated content may contain inaccuracies due to LLM hallucination; guardrails such 
as source-grounded generation and retrieval citations will be implemented to reduce this risk, 
and benchmarks will be defined to measure output quality. 
Moreover, the Scheduler and Progress Tracker rely on sustained student engagement, which cannot be guaranteed at MVP stage. 
Context window and GPU constraints may limit performance on very large course materials; document chunking and 
model quantization will be explored to address this.

# Conclusion

The project scope includes deploying and coordinating multiple agents, 
managing a local LLM infrastructure stack, and ensuring observability and reproducibility. 
Future extensions could include concept map generation, broader user evaluation, 
and model optimization for faster local inference.

# Declaration of AI use

AI was used to assist with drafting, editing, and refining sections of this proposal, and to generate the agent architecture diagram. All content was reviewed, verified, and approved by the authors.


# References

\small
* Cherry, Kendra. 2026. “How to Learn More Effectively.” With Amy Morin. Verywell Mind, February 24. https://www.verywellmind.com/how-to-become-a-more-effective-learner-2795162.
* Córdova-Esparza, Diana-Margarita. 2025. “AI-Powered Educational Agents: Opportunities, Innovations, and Ethical Challenges.” Information 16 (6): 469. https://doi.org/10.3390/info16060469.
* Dunlosky, John, Katherine A. Rawson, Elizabeth J. Marsh, Mitchell J. Nathan, and Daniel T. Willingham. 2013. “Improving Students’ Learning With Effective Learning Techniques: Promising Directions From Cognitive and Educational Psychology.” Psychological Science in the Public Interest 14 (1): 4–58. https://doi.org/10.1177/1529100612453266.
* FastAPI. 2026. “FastAPI Documentation.” April 17. https://fastapi.tiangolo.com/.
* HuggingFace. 2026. “Qwen3-30B Instruct.” April 17. https://huggingface.co/Qwen/Qwen3-30B-A3B-Instruct-2507.
* React. 2026. “React Documentation.” April 17. https://react.dev/.
* Wang, Tianfu, Yi Zhan, Jianxun Lian, et al. 2025. “LLM-Powered Multi-Agent Framework for Goal-Oriented Learning in Intelligent Tutoring System.” arXiv:2501.15749. Preprint, arXiv, January 27. https://doi.org/10.48550/arXiv.2501.15749.
\normalsize