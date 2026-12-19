"""Local durable case/model/dataset/job/campaign catalog."""
from copy import deepcopy
from datetime import datetime,timezone
import json
from pathlib import Path
import threading
import time
import uuid

ROOT=Path(__file__).resolve().parent
WORK=ROOT/'workspace'


class Store:
    def __init__(self,root=WORK):
        self.root=Path(root);self.root.mkdir(parents=True,exist_ok=True)
        self.file=self.root/'catalog.json';self.lock=threading.RLock()
        self.data=json.loads(self.file.read_text()) if self.file.exists() else {k:{} for k in ('cases','datasets','models','jobs','campaigns')}
        for job in self.data['jobs'].values():
            if job['status'] in ('queued','running'):job.update(status='interrupted',error='Server restarted; campaign evidence/checkpoints are retained')
        self.persist()

    def persist(self):
        temp=self.file.with_suffix('.tmp')
        content=json.dumps(self.data,indent=2,allow_nan=False)
        # Windows sync/indexing software can briefly hold either file open.
        # Retry the complete atomic write while the caller retains the lock.
        for attempt in range(8):
            try:
                temp.write_text(content,encoding='utf-8');temp.replace(self.file)
                return
            except PermissionError:
                if attempt==7:raise
                time.sleep(.025*(attempt+1))

    def add(self,group,value,key=None):
        with self.lock:
            key=key or uuid.uuid4().hex;self.data[group][key]=dict(value,id=key)
            self.persist();return key

    def get(self,group,key):
        with self.lock:
            if key not in self.data[group]:raise ValueError(f'Unknown {group} ID')
            return deepcopy(self.data[group][key])

    def update(self,group,key,**changes):
        with self.lock:
            self.data[group][key].update(changes);self.persist()

    def catalog(self):
        with self.lock:return deepcopy(self.data)
