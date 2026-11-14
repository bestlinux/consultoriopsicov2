"""
Entrypoint compatível com o padrão do Streamlit Community Cloud (streamlit_app.py).
Executa o arquivo principal app.py a cada ciclo do Streamlit.
"""
import os
import runpy

runpy.run_path(os.path.join(os.path.dirname(__file__), "app.py"), run_name="__main__")
