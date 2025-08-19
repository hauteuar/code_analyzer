from setuptools import setup, find_packages

setup(
    name="code_analyzer_backend",
    version="0.0.1",
    packages=find_packages(),
    install_requires=[
        "fastapi",
        "uvicorn",
        "sqlalchemy",
        "antlr4-python3-runtime",
    ],
)
