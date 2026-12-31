# Loading environment for ONE library in Experiment 3. DRAFT for review.
#
# build.sh builds it twice from the same packages, without network:
#   --target control    normal Python, for the check without a policy
#   --target enforcer   the same, with PickleBall's enforcer in place of pickle.py
#
# BASE is a Debian 12 image with Python 3.11, given by digest. PickleBall's enforcer image
# is Debian 12 too. The packages come from wheels that build.sh fetched and checked against
# the lock file, so nothing is installed that the lock file does not name.
ARG BASE
FROM ${BASE} AS control
ARG TORCH_VERSION=none
COPY lock.txt /opt/lock.txt
COPY wheels /opt/wheels
COPY sources.txt sources /opt/sources/
COPY library /opt/library
COPY library-commit.txt /opt/library-commit.txt
ENV VIRTUAL_ENV=/opt/venv PATH=/opt/venv/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
RUN python3 -m venv --without-pip $VIRTUAL_ENV \
 && if [ -s /opt/lock.txt ]; then \
      PYTHONPATH=$(echo /opt/wheels/pip-*.whl) python3 -m pip install --no-index --no-deps --no-cache-dir --only-binary :all: \
        --require-hashes --find-links /opt/wheels -r /opt/lock.txt; \
    fi \
 && if [ -s /opt/sources/sources.txt ]; then \
      PYTHONPATH=$(echo /opt/wheels/pip-*.whl) python3 -m pip install --no-index --no-deps --no-cache-dir --no-build-isolation \
        $(ls -d /opt/sources/* | grep -v sources.txt); \
    fi \
 && if [ "$(cat /opt/library-commit.txt)" != none ]; then \
      PYTHONPATH=$(echo /opt/wheels/pip-*.whl) python3 -m pip install --no-index --no-deps --no-cache-dir --no-build-isolation /opt/library; \
    fi \
 && rm -rf /opt/wheels /opt/sources /opt/library
# Section 11: the build stops if the installed PyTorch version is not the planned one.
RUN python3 -c "import sys; v='${TORCH_VERSION}'; sys.exit(0 if v == 'none' else __import__('importlib.metadata').metadata.version('torch').split('+')[0] != v)"
RUN dpkg-query -W > /opt/system-packages.txt \
 && python3 -c "import importlib.metadata as m; print('\n'.join(sorted(d.metadata['Name'] + '==' + d.version for d in m.distributions())))" > /opt/python-packages.txt
RUN mkdir -p /root/policies

FROM control AS enforcer
COPY enforce.py /usr/lib/python3.11/pickle.py
COPY pklballcheck.py /usr/lib/python3.11/pklballcheck.py
RUN rm -f /usr/lib/python3.11/__pycache__/pickle.*.pyc && python3 -c "import pickle; pickle.StubObject"
