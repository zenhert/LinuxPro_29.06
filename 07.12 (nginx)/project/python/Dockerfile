FROM python:3.10-slim
ENV APP_ROOT /src
RUN mkdir ${APP_ROOT}
WORKDIR ${APP_ROOT}
COPY requirements.txt ${APP_ROOT}/requirements.txt
RUN pip install -r ${APP_ROOT}/requirements.txt
ADD . ${APP_ROOT}
