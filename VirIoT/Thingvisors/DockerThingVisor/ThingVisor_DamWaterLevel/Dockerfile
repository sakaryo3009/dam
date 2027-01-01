FROM python:3.9-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY dam_sim.py thingVisor_dam.py ./
CMD ["python", "-u", "thingVisor_dam.py"]
