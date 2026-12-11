FROM apache/airflow:2.10.4-python3.12

USER airflow
WORKDIR /opt/airflow
COPY --chown=airflow:root airflow/requirements.txt /tmp/opspulse-requirements.txt
RUN pip install --no-cache-dir -r /tmp/opspulse-requirements.txt
COPY --chown=airflow:root backend/opspulse /opt/airflow/opspulse
COPY --chown=airflow:root dbt /opt/airflow/dbt
COPY --chown=airflow:root airflow/dags /opt/airflow/dags
ENV PYTHONPATH=/opt/airflow
