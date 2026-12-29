import os
import io
import json
import time
import sqlite3
import hashlib
from datetime import datetime
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from fdss_engine import load_rules, evaluate_applicant

# ==============================================================================
# KONFIGURASI HALAMAN & GAYA ANTARMUKA PROFESIONAL
# ==============================================================================
st.set_page_config(
    page_title="SPK KIP Kuliah - Universitas Lembah Dempo",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded"
)
# ==========================================
# CUSTOM SIDEBAR - REALTIME DATABASE THEME
# ==========================================

st.markdown("""
<style>

/* Tema sidebar biru muda seperti Firebase Realtime Database */
section[data-testid="stSidebar"],
