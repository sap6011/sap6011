# Saptarshi Kuila

**Data Science master's student · Monash University, Melbourne**
Building LLM systems end to end: RAG, multi-agent architectures, and the evals that keep them honest.

Previously 2.5 years at PwC India in analytics and process mining. Currently in India, moving back to Australia. Open to data science and AI engineering internships.

[Portfolio](https://sap6011.github.io) · [LinkedIn](https://www.linkedin.com/in/saptarshi-kuila-815b2b1b4/) · [Email](mailto:kuilasap6011@gmail.com)

## Signal

**Now**  Minor thesis on behavioral memory profiling and tier-assignment policy for multi-agent LLM deployments on heterogeneous edge-cloud infrastructure.
**WAM**  86 at Monash (Master of Data Science, C6004)
**Stack today**  Python, PyTorch, LangGraph, FastAPI, Kubernetes, Spark, GCP, AWS
**Writing**  LLM eval harnesses, agent security patterns, cost-aware inference

## Selected work

### [rag-pilot](https://github.com/sap6011/rag-pilot)
Local-first RAG over coursework notes. Ollama with Llama 3.2 3B, ChromaDB, sentence-transformers, served via FastAPI. Built-in eval harness so every retrieval change is measured against the same test set.
`python` `ollama` `chromadb` `fastapi`

### [BankGuard](https://github.com/sap6011/bank-guard)
Multi-agent fraud detection on LangGraph and AWS Bedrock, with Semantic Kernel and Hugging Face in the mix. Untrusted tool output is quarantined in a dedicated state field to blunt prompt injection.
`langgraph` `bedrock` `semantic-kernel`

### [Aussie EcoLens](https://github.com/sap6011/aussie-ecolens)
Team-built wildlife identification platform on a multi-cloud AWS and GCP serverless architecture. MegaDetector v5a for detection, SpeciesNet for classification.
`aws` `gcp` `serverless` `cv`

### [CloudEco](https://github.com/sap6011/cloudeco)
Wildlife detection API (FastAPI, YOLOv8n, Redis caching) on a manually configured kubeadm Kubernetes cluster across 3 GCP VMs. Load tested with Locust across pod configurations.
`kubernetes` `yolov8` `gcp` `locust`

Also: a search recommendation engine (TF-IDF, CTR, recency scoring, evaluated with NDCG@K), a BiLSTM tweet emotion classifier, and SolarRisk, an ARIMA-based satellite collision risk framework.

## How I build

Ship a working baseline. Change one thing. Re-run the same eval set. Log every experiment with hypothesis, before and after numbers, verdict, and commit hash. No vibes-based engineering.

## Open source

Contributions across several Python projects: SMTP email destination for **drt**, Starlette integration and caching for **wireup**, data cleanup tooling with pytest coverage for **PDSNO**, a lunar cycle neuron for **meeko-nerve-center**. Currently contributing to **opendraft**.

## Stack

**Core**  Python, R, Bash, SQL
**ML and DS**  PyTorch, TensorFlow, scikit-learn, pandas, NumPy, OpenCV
**LLM and agents**  LangChain, LangGraph, Ollama, Hugging Face, ChromaDB, Semantic Kernel
**Serving**  FastAPI, Docker, Kubernetes, Nginx
**Cloud**  GCP, AWS, Azure, Oracle
**Data**  Spark, Kafka, Hadoop, Snowflake, Postgres, MongoDB, Redis
**Observability**  Locust, Postman, Power BI

## Elsewhere

Ex table tennis player (actually professional, not hobbyist). Now I smash bugs instead.

![GitHub stats](https://github-readme-stats.vercel.app/api?username=sap6011&theme=dark&hide_border=true&include_all_commits=false&count_private=false)
![Top languages](https://github-readme-stats.vercel.app/api/top-langs/?username=sap6011&theme=dark&hide_border=true&layout=compact)
