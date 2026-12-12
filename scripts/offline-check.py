import json,sys
p=json.load(open(sys.argv[1],encoding="utf-8-sig"));q=json.load(open(sys.argv[2]));R=p["resource_changes"];v=p["variables"];pre,env=v["prefix"]["value"],v["env"]["value"]
t=json.dumps([x["change"]["after"]for x in R],separators=(",",":"));c=t.count
U=json.dumps(q,separators=(",",":")).replace("${prefix}",pre).replace("${env}",env);u=json.loads(U)
d=json.loads(next(x["change"]["after"]["policy_document"]for x in R if x["type"]=="alicloud_ram_policy"))
A=[c('"acl":"private"')==3,c('"sse_algorithm":"KMS"')==3,c('"kms_master_key_id"')==3,c('"block_public_access":true')==3,c('"allow_empty_referer":false')==3,c('"GET","PUT","HEAD"')==3,c('"allowed_origins"')==3,c('"referer_list"')==3,c('"force_destroy":false')==3,c('"status":"Enabled"')==2,c('"versioning":[]')==1,c('"days":30}')==2,c('"expiration":[]')==2,c('"days":7,')==1,c('"days":3}')==1,c('"days":7}')==2,c('"storage_class":"IA"')==1,c('"storage_class":"Archive"')==1,c('"days":180')==1,c('"prefix":null')==3,c('"transitions":[]')==2,c('"media-noncurrent')==1,c('"exports-expire')==1,c('"backups-tier')==1,c('"policy_type"')==1,c('"role_name":"clawhunt-app-dev"')==1,c('"policy_name"')==2,c('"force":true')==1,c("oss:DeleteObject")==1,c("oss:PutObject")==2,c("oss:GetObject")==1,c('"allowed_headers"')==3,c('"expose_headers"')==3,c('"max_age_seconds"')==3]
A+=[c(f'"bucket":"{pre}-{env}-{b}"')==3 for b in "media exports backups".split()]
A+=[u==d,len(d["Statement"])==2,"${"not in U,"Deny"not in U]
bad=[i+1 for i,x in enumerate(A)if not x];print(len(A),"assertions,",len(bad),"failed");print("FAIL "+" ".join(map(str,bad))if bad else "OFFLINE_CHECK_OK");sys.exit(any(bad))
