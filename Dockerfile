FROM python:3.12-slim
# 容器裡沒有 aws 指令，life/bedrock.py 會改用 boto3
RUN pip install --no-cache-dir boto3
WORKDIR /app
COPY life ./life
COPY web ./web
# 彩排過的旁白和診斷書，現場秒回
COPY cache ./cache
COPY server.py .
ENV LIFE_HOST=0.0.0.0 LIFE_PORT=8790 PYTHONUNBUFFERED=1
EXPOSE 8790
CMD ["python3", "server.py"]
