import json,sys
p=json.load(open(sys.argv[1],encoding="utf-8-sig"));R=p["resource_changes"];V=p["variables"]
t=json.dumps([x["change"]["after"]for x in R],separators=(",",":"));c=t.count
S='''acl private sse_algorithm KMS block_public allow_empty allowed_methods "GET" "PUT" "HEAD" origins referer_list force_destroy versioning Enabled noncurrent_version "days":30 "expiration":[] "days":7, "days":3} "days":7} "IA" "Archive" "days":180 "prefix":null "transitions":[] media-noncurrent exports-expire backups-tier policy_type clawhunt-app-dev policy_name "force":true headers max_age dev-media dev-exports dev-backups'''.split();N=[3,3,3,3,3,3,3,3,3,3,3,3,3,3,2,6,3,2,1,1,2,1,1,1,3,2,1,1,1,1,1,2,1,6,3,4,4,4]
A=[c(s)==n for s,n in zip(S,N)]
K=[x["change"]["after"]["server_side_encryption_rule"][0]for x in R if x["type"]=="alicloud_oss_bucket"]
A+=[len(K)==3 and all(x["kms_master_key_id"]==V["kms_key_id"]["value"]and x["sse_algorithm"]=="KMS"for x in K),"Deny"not in t,"${"not in t]
bad=[i+1 for i,x in enumerate(A)if not x];print(f"{len(A)}/{len(bad)}");print("OFFLINE_CHECK_OK"if not bad else"FAIL "+str(bad));sys.exit(any(bad))