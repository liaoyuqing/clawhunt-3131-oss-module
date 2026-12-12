import json,sys
p=json.load(open(sys.argv[1],encoding="utf-8-sig"));V={k:v["value"]for k,v in p["variables"].items()}
m=p["planned_values"]["root_module"];R=m.get("resources",[])+m.get("child_modules",[{}])[0].get("resources",[])
G=lambda t:[x["values"]for x in R if x["type"]==t]
B={x["name"]:x["values"]for x in R if x["type"]=="alicloud_oss_bucket"}
P=G("alicloud_oss_bucket_public_access_block");F=G("alicloud_oss_bucket_referer")
M={x["type"]:x["values"]for x in R if x["type"].startswith("alicloud_ram_")}
A=[]
def K(v):A.append(bool(v))
def L(b):return B[b]["lifecycle_rule"][0]
def Q(b,k):return(B[b]["lifecycle_rule"][0].get(k)or[{}])[0]
for b in B:
 s=(B[b].get("server_side_encryption_rule")or[{}])[0];c=(B[b].get("cors_rule")or[{}])[0]
 K(B[b]["bucket"]==f'{V["prefix"]}-{V["env"]}-{b}'and B[b]["acl"]=="private"and s.get("sse_algorithm")=="KMS"and s.get("kms_master_key_id")==V["kms_key_id"]and c.get("allowed_methods")==["GET","PUT","HEAD"]and c.get("allowed_origins")==V["cors_origins"])
K(B["media"]["versioning"]==[{"status":"Enabled"}])
K(B["backups"]["versioning"]==[{"status":"Enabled"}])
K(B["exports"]["versioning"]==[])
e=L("exports");K(e["id"]=="exports-expire-7d"and Q("exports","expiration").get("days")==7 and Q("exports","abort_multipart_upload").get("days")==3)
m=L("media");K(m["id"]=="media-noncurrent-version-expire-30d"and Q("media","noncurrent_version_expiration").get("days")==30 and Q("media","abort_multipart_upload").get("days")==7 and not m["expiration"])
d=L("backups");T={x["storage_class"]:x["days"]for x in d["transitions"]}
K(d["id"]=="backups-tier-and-expire"and T["IA"]==30 and T["Archive"]==180 and Q("backups","noncurrent_version_expiration").get("days")==30 and Q("backups","abort_multipart_upload").get("days")==7)
K(len(P)==3)
K(all(x["block_public_access"]for x in P))
K({x["bucket"]for x in P}=={x["bucket"]for x in B.values()})
K(len(F)==3)
K(all(x["allow_empty_referer"]is False for x in F))
K(all(x["referer_list"]==V["cors_origins"]for x in F))
K({x["bucket"]for x in F}=={x["bucket"]for x in B.values()})
pol=json.loads(M["alicloud_ram_policy"]["policy_document"])
x=json.load(open(sys.argv[2],encoding="utf-8-sig"));x=json.loads(json.dumps(x).replace("${prefix}",V["prefix"]).replace("${env}",V["env"]))
K(pol==x)
S={x["Sid"]:x for x in pol["Statement"]}
K(S["BackupsWriteOnly"]["Action"]==["oss:PutObject","oss:GetObject"])
K(S["MediaAndExportsObjectReadWrite"]["Action"]==["oss:PutObject","oss:GetObject","oss:DeleteObject"])
K(M["alicloud_ram_role_policy_attachment"]["role_name"]==V["app_role_name"])
bad=[i+1 for i,v in enumerate(A)if not v];print(f"{len(A)} assertions, {len(bad)} failed");print("FAIL "+",".join(map(str,bad))if bad else"")
print("OFFLINE_CHECK_OK"if not bad else"OFFLINE_CHECK_FAIL");sys.exit(bool(bad))
