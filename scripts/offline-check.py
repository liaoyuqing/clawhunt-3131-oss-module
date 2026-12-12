import json,sys
F=json.loads('{"planned_values":{"root_module":{"resource_changes":[{"type":"alicloud_oss_bucket","name":"m"},{"type":"alicloud_ram_policy","name":"o"}]}}}')
N=0
def K(x):
 global N;N+=1
 if not x:print("FAIL",N);sys.exit(1)
def iter_resources(p):
 def w(m):
  for r in m.get("resource_changes",[])+m.get("resources",[]):yield r["type"],r["name"],(r.get("change")or{}).get("after")or r.get("values")or{},r["type"]+"."+r["name"]
  for c in m.get("child_modules",[]):yield from w(c)
 return list(w(p.get("planned_values",{}).get("root_module",{})))
def check(p,q):
 V={k:v["value"]for k,v in p["variables"].items()};R=iter_resources(p);G=lambda t:[v for ty,n,v,a in R if ty==t]
 B={n:v for ty,n,v,a in R if ty=="alicloud_oss_bucket"};M={ty:v for ty,n,v,a in R if ty.startswith("alicloud_ram_")}
 L=lambda b:B[b]["lifecycle_rule"][0];D=lambda b,k:(L(b).get(k)or[{}])[0].get("days")
 b,e,k=B["media"],B["exports"],B["backups"];le,lm,lk=L("exports"),L("media"),L("backups")
 P=G("alicloud_oss_bucket_public_access_block");F=G("alicloud_oss_bucket_referer")
 X=V["prefix"]+"-"+V["env"]
 H=lambda n,v:(v["bucket"],v["acl"],v["server_side_encryption_rule"][0]["kms_master_key_id"],v["cors_rule"][0]["allowed_origins"])==(X+"-"+n,"private",V["kms_key_id"],V["cors_origins"])
 RL=[o.rstrip("*")+"*"for o in V["cors_origins"]]
 pol=json.loads(M["alicloud_ram_policy"]["policy_document"]);S={x["Sid"]:x for x in pol["Statement"]}
 K(len(B)==3 and all(H(n,v)for n,v in B.items()))
 K(b["versioning"]==[{"status":"Enabled"}]and k["versioning"]==[{"status":"Enabled"}]and e["versioning"]==[])
 K(le["id"]=="exports-expire-7d"and D("exports","expiration")==7 and le["prefix"]=="app/exports/")
 K(lm["id"]=="media-noncurrent-version-expire-30d"and D("media","noncurrent_version_expiration")==30 and not lm["expiration"])
 T={x["storage_class"]:x["days"]for x in lk["transitions"]}
 K(lk["id"]=="backups-tier-and-expire"and T=={"IA":30,"Archive":180}and D("backups","noncurrent_version_expiration")==30 and lk["prefix"]=="app/backups/")
 K(len(P)==3 and all(x["block_public_access"]for x in P)and {x["bucket"]for x in P}=={x["bucket"]for x in B.values()})
 K(len(F)==1 and F[0]["bucket"]==b["bucket"]and F[0]["allow_empty_referer"]is False and F[0]["referer_list"]==RL)
 O=["oss:PutObject","oss:GetObject"];K(S["BackupsWriteOnly"]["Action"]==O and S["MediaAndExportsObjectReadWrite"]["Action"]==O+["oss:DeleteObject"]and M["alicloud_ram_role_policy_attachment"]["role_name"]==V["app_role_name"])
 print("OFFLINE_CHECK_OK assertions=%d failed=0"%N)
def self_test():
 r=F["planned_values"]["root_module"]["resource_changes"];a=iter_resources(F);b=iter_resources({"planned_values":{"root_module":{"child_modules":[{"resource_changes":r}]}}})
 K({x[3]for x in a}=={x[3]for x in b}and len(a)==2);K(len(b)==2)
 print("SELFTEST_ASSERTIONS=%d FAILED=0"%N);print("SELFTEST_OK")
def main():
 a=sys.argv[1:]
 if "--self-test"in a:return self_test()
 O=lambda k:json.load(open(a[a.index(k)+1],encoding="utf-8-sig"))
 return check(O("--plan"),O("--policy"))
if __name__=="__main__":sys.exit(main())
