FROM python:3.14-slim
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV TZ=America/Recife
ENV ORACLE_HOME=/opt/oracle/instantclient_23_26
ENV LD_LIBRARY_PATH="${ORACLE_HOME}${LD_LIBRARY_PATH:+:${LD_LIBRARY_PATH}}"
ENV PATH=$ORACLE_HOME:$PATH
WORKDIR /app

RUN apt-get update && apt-get install -y \
    libaio1t64 \
    libatomic1 \
    tzdata \
    curl \
    unzip \
    cron \
    --no-install-recommends \
    && ln -sf /usr/lib/$(uname -m)-linux-gnu/libaio.so.1t64 /usr/lib/$(uname -m)-linux-gnu/libaio.so.1 \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

RUN mkdir -p /opt/oracle \
    && curl -o /tmp/instantclient.zip https://download.oracle.com/otn_software/linux/instantclient/2326200v2/instantclient-basiclite-linux.x64-23.26.2.0.0.zip \
    && unzip /tmp/instantclient.zip -d /opt/oracle/ \
    && rm /tmp/instantclient.zip \
    && ln -s /opt/oracle/instantclient_23_26 /opt/oracle/instantclient \
    && echo /opt/oracle/instantclient > /etc/ld.so.conf.d/oracle-instantclient.conf \
    && ldconfig
ENV VIRTUAL_ENV=/app/.venv

RUN python3 -m venv $VIRTUAL_ENV
ENV PATH="$VIRTUAL_ENV/bin:$PATH"
COPY requirements.txt .

RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

RUN playwright install --with-deps chromium

COPY . .

RUN echo "TZ=${TZ}" >> /etc/cron.d/sitef-crontab \
    && echo "ORACLE_HOME=/opt/oracle/instantclient_23_26" >> /etc/cron.d/sitef-crontab \
    && echo "LD_LIBRARY_PATH=/opt/oracle/instantclient_23_26" >> /etc/cron.d/sitef-crontab \
    && echo "PATH=/app/.venv/bin:/usr/local/bin:/usr/bin:/bin:/opt/oracle/instantclient_23_26" >> /etc/cron.d/sitef-crontab \
    && echo "*/2 * * * * root cd /app && . /app/.env.cron && python3 -m automacao_sitef.pipeline >> /var/log/cron.log 2>&1" >> /etc/cron.d/sitef-crontab \
    && echo "" >> /etc/cron.d/sitef-crontab
RUN chmod 0644 /etc/cron.d/sitef-crontab 
RUN touch /var/log/cron.log
CMD ["sh", "-c", "ln -snf /usr/share/zoneinfo/${TZ} /etc/localtime && echo ${TZ} > /etc/timezone && export -p > /app/.env.cron && cron -f"]
# CMD ["python", "app.py"] - 207692
