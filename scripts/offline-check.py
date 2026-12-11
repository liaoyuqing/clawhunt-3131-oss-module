import json,sys
with open(sys.argv[1],encoding="utf-8-sig")as f:p=json.load(f)
with open(sys.argv[2],encoding="utf-8")as f:q=json.load(f)
R=p["resource_changes"];D={x["name"]:x["change"]["after"]for x in R if x["type"]=="alicloud_oss_bucket"}
V=p["variables"];pre,env=V["prefix"]["value"],V["env"]["value"]
m,e,k=D["media"],D["exports"],D["backups"];B=[("media",m),("exports",e),("backups",k)]
L="lifecycle_rule";M=m[L][0];E=e[L][0];K=k[L][0];T=K["transitions"];P={(x["days"],x["storage_class"])for x in T}
C=[E["id"]=="exports-expire-7d",E["expiration"][0]["days"]==7,m["versioning"][0]["status"]=="Enabled",M["noncurrent_version_expiration"][0]["days"]==30,not M["expiration"],k["versioning"][0]["status"]=="Enabled",(30,"IA")in P and K["prefix"]=="app/backups/",(180,"Archive")in P,not K["noncurrent_version_expiration"],len(T)==2,"versioning"not in e or not e["versioning"]or e["versioning"][0]["status"]!="Enabled"]
S=[x["server_side_encryption_rule"][0]for _,x in B]
C+=[all(x["sse_algorithm"]=="KMS"and x["kms_master_key_id"]for x in S),len(S)==3]
C+=[all(x["acl"]=="private"for _,x in B)]
Z=[x["change"]["after"]for x in R if x["type"]=="alicloud_oss_bucket_public_access_block"]
C+=[len(Z)==3,all(x["block_public_access"]is True for x in Z)]
O=[x["cors_rule"][0]for _,x in B]
C+=[all(set(x["allowed_methods"])=={"GET","PUT","HEAD"}for x in O),all(x["allowed_origins"]and all("*"not in y for y in x["allowed_origins"])for x in O)]
F=[x["change"]["after"]for x in R if x["type"]=="alicloud_oss_bucket_referer"]
C+=[len(F)==3 and all(x["allow_empty_referer"]is False and set(x["referer_list"])==set(V["cors_origins"]["value"])for x in F)]
C+=[all(x["bucket"]==f"{pre}-{env}-{n}"for n,x in B),all(x["force_destroy"]is False for _,x in B)]
d=json.loads([x["change"]["after"]for x in R if x["type"]=="alicloud_ram_policy"][0]["policy_document"]);s=d["Statement"]
C+=[all(x["Effect"]=="Allow"for x in s)]
mb,eb,kb=m["bucket"],e["bucket"],k["bucket"];rs={r for x in s for r in x["Resource"]}
C+=[all(f"acs:oss:*:*:{x['bucket']}/app/{n}/*"in rs for n,x in B),not any(r.endswith(mb)for r in rs)]
ba=set(s[1]["Action"]);C+=[{"oss:PutObject","oss:GetObject"}<=ba and not any("Delete"in x for x in ba),"oss:ListMultipartUploadParts"in ba]
ma=set(s[0]["Action"]);rr=[x["change"]["after"]for x in R if x["type"]=="alicloud_ram_role"]
if not rr:
 print("FAIL alicloud_ram_role missing in plan");sys.exit(1)
role=rr[0].get("role_name")or rr[0].get("name");attach=[x["change"]["after"]for x in R if x["type"]=="alicloud_ram_role_policy_attachment"]
C+=[len(rr)==1,{"oss:PutObject","oss:GetObject","oss:DeleteObject"}<=ma,bool(role)and bool(attach)and attach[0]["role_name"]==role]
pr={r for x in q["Statement"]for r in x["Resource"]}
C+=[q["Version"]=="1",all(x["Effect"]=="Allow"for x in q["Statement"]),len(pr)==3]
qb=[x for x in q["Statement"]if any("/app/backups/*"in r for r in x["Resource"])][0]
C+=[{"oss:PutObject","oss:GetObject"}<=set(qb["Action"])and not any("Delete"in a for a in qb["Action"])]
C+=[len(D)==3,len(B)==3,len(P)==2,len(s)==2,len(pr)==3]
bad=[i+1 for i,x in enumerate(C)if not x];print(f"{len(C)} assertions, {len(bad)} failed");print("FAIL "+" ".join(map(str,bad)))if bad else print("OFFLINE_CHECK_OK");sys.exit(1 if bad else 0)
