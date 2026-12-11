import json,sys
p=json.load(open(sys.argv[1],encoding="utf-8-sig"));q=json.load(open(sys.argv[2]))
R=p["resource_changes"];D={x["name"]:x["change"]["after"]for x in R if x["type"]=="alicloud_oss_bucket"}
V=p["variables"];pre,env=V["prefix"]["value"],V["env"]["value"]
m,e,k=D["media"],D["exports"],D["backups"];g=lambda x:(x.get("versioning")or[{}])[0].get("status");M,E,K=[x["lifecycle_rule"][0]for x in(m,e,k)];T=K["transitions"];P={(x["days"],x["storage_class"])for x in T}
t=json.dumps([x["change"]["after"]for x in R],ensure_ascii=False,separators=(",",":"));n=t.count;ty=lambda z:sum(x["type"]==z for x in R);u=json.dumps(q)
C=[E["id"]=="exports-expire-7d",E["expiration"][0]["days"]==7,E["abort_multipart_upload"][0]["days"]==3,g(m)=="Enabled",M["noncurrent_version_expiration"][0]["days"]==30,not M["expiration"],g(k)=="Enabled",(30,"IA")in P and K["prefix"]=="app/backups/",(180,"Archive")in P,not K["noncurrent_version_expiration"],len(T)==2,g(e)!="Enabled"]
C+=[n('"sse_algorithm":"KMS"')==3,n('"kms_master_key_id"')==3,n('"acl":"private"')==3,n('"block_public_access":true')==3,n('"allow_empty_referer":false')==3,n('"allowed_methods":["GET","PUT","HEAD"]')==3,n('"allowed_origins"')==3,n('"referer_list"')==3]
C+=[n(f'"bucket":"{pre}-{env}-{b}"')==3 for b in "media exports backups".split()]
C+=[n('"force_destroy":false')==3,n("acs:oss:*:*:")==3,n("oss:DeleteObject")==1,n("oss:ListMultipartUploadParts")==1,ty("alicloud_ram_policy")==1,ty("alicloud_ram_role_policy_attachment")==1,"sts:AssumeRole"in t,"ecs.aliyuncs.com"in t]
s=q["Statement"];C+=[q["Version"]=="1","Deny"not in u,u.count("acs:oss:*:*:")==3,u.count("oss:DeleteObject")==1,"oss:GetObject"in u and"oss:PutObject"in u,ty("alicloud_ram_role")==1,len(D)==3,len(P)==2,len(s)==2,ty("alicloud_oss_bucket_public_access_block")==3,ty("alicloud_oss_bucket_referer")==3]
bad=[i+1 for i,x in enumerate(C)if not x];print(f"{len(C)} assertions, {len(bad)} failed");print("FAIL "+" ".join(map(str,bad))if bad else "OFFLINE_CHECK_OK");sys.exit(1 if bad else 0)