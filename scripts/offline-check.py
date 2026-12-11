import json,sys
p=json.load(open(sys.argv[1],encoding="utf-8-sig"));q=json.load(open(sys.argv[2],encoding="utf-8"))
R=p["resource_changes"];D={x["name"]:x["change"]["after"]for x in R if x["type"]=="alicloud_oss_bucket"}
m,e,k=D["media"],D["exports"],D["backups"];B=[("media",m),("exports",e),("backups",k)]
L="lifecycle_rule";M=m[L][0];E=e[L][0];K=k[L][0];T=K["transitions"];P={(x["days"],x["storage_class"])for x in T}
C=[E["id"]=="exports-expire-7d",E["expiration"][0]["days"]==7,m["versioning"][0]["status"]=="Enabled",M["noncurrent_version_expiration"][0]["days"]==30,not M["expiration"],k["versioning"][0]["status"]=="Enabled",(30,"IA")in P and K["prefix"]=="app/backups/",(180,"Archive")in P,K["noncurrent_version_expiration"][0]["days"]==30,len(T)==2,"versioning"not in e or not e["versioning"]or e["versioning"][0]["status"]!="Enabled"]
S=[x["server_side_encryption_rule"][0]for _,x in B]
C+=[all(x["sse_algorithm"]=="KMS"and x["kms_master_key_id"]for x in S),len(S)==3]
C+=[all(x["acl"]=="private"for _,x in B)]
Z=[x["change"]["after"]for x in R if x["type"]=="alicloud_oss_bucket_public_access_block"]
C+=[len(Z)==3,all(x["block_public_access"]is True for x in Z)]
O=[x["cors_rule"][0]for _,x in B];F=[x["referer_config"][0]for _,x in B]
C+=[all(set(x["allowed_methods"])=={"GET","PUT","HEAD"}for x in O),all(x["allowed_origins"]and all("*"not in y for y in x["allowed_origins"])for x in O),all(y["allow_empty"]is False and y["referers"]==x["allowed_origins"]for x,y in zip(O,F))]
C+=[all(x["bucket"].endswith("-"+n)for n,x in B),all(x["force_destroy"]is False for _,x in B)]
d=json.loads([x["change"]["after"]for x in R if x["type"]=="alicloud_ram_policy"][0]["policy_document"]);s=d["Statement"]
C+=[all(x["Effect"]=="Allow"for x in s)]
mb,eb,kb=m["bucket"],e["bucket"],k["bucket"];rs={r for x in s for r in x["Resource"]}
C+=[all(f"acs:oss:*:*:{x['bucket']}/app/{n}/*"in rs for n,x in B),not any(r.endswith(mb)for r in rs)]
ba=set(s[1]["Action"]);C+=[not any("Delete"in x for x in ba),"oss:ListMultipartUploadParts"in ba]
ma=set(s[0]["Action"]);C+=[{"oss:PutObject","oss:GetObject","oss:DeleteObject"}<=ma,[x["change"]["after"]for x in R if x["type"]=="alicloud_ram_role_policy_attachment"][0]["role_name"]=="clawhunt-app-dev"]
pr={r for x in q["Statement"]for r in x["Resource"]}
C+=[q["Version"]=="1",all(x["Effect"]=="Allow"for x in q["Statement"]),len(pr)==3,all("Delete"not in y for x in q["Statement"]if any("/app/backups/*"in r for r in x["Resource"])for y in x["Action"])]
C+=[len(D)==3,len(B)==3,len(P)==2,len(s)==2,len(pr)==3]
bad=[i+1 for i,x in enumerate(C)if not x];print(f"{len(C)} assertions, {len(bad)} failed");print("FAIL "+" ".join(map(str,bad)))if bad else print("OFFLINE_CHECK_OK");sys.exit(1 if bad else 0)