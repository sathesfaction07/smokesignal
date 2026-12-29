"""
monitoring/aws.py — AWS clients that are created on first use.

Importing the program, running its tests or using local mode therefore needs no AWS setup.
"""

from config import AWS_REGION


class LazyClient:
    def __init__(self, service: str):
        self._service = service

    def __getattr__(self, name):
        if name.startswith("_"):  # Python looking around, not a call to AWS
            raise AttributeError(name)
        import boto3

        client = boto3.client(self._service, region_name=AWS_REGION)
        value = getattr(client, name)
        self.__dict__[name] = value
        return value
