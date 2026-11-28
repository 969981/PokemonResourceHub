import argparse
import json
from resourcehub.resolver import ResourceResolver

def configure(sub):
    b=sub.add_parser("build-unified")
    b.add_argument("--snapshot",required=True)
    b.add_argument("--out",required=True)
    q=sub.add_parser("resolve")
    q.add_argument("--db",required=True);q.add_argument("--assets",required=True)
    q.add_argument("--source",required=True);q.add_argument("--namespace",required=True)
    q.add_argument("--kind",required=True);q.add_argument("--id",required=True)
    q.add_argument("--variant",default="");q.add_argument("--allow-candidate",action="store_true")
    q.add_argument("--allow-placeholder",action="store_true")
    p=sub.add_parser("resolve-pokemon")
    p.add_argument("--db",required=True);p.add_argument("--assets",required=True)
    p.add_argument("--species",required=True,type=int);p.add_argument("--form",default=0,type=int)
    p.add_argument("--gender",default=0,type=int);p.add_argument("--argument",default=0,type=int)
    p.add_argument("--context",default="Gen9a");p.add_argument("--style",choices=["a","b","c"],default="b")
    p.add_argument("--shiny",action="store_true");p.add_argument("--fallback",action="store_true")

def run(args):
    if args.command=="build-unified":
        from resourcehub.database.unified import build_snapshot
        return build_snapshot(args.snapshot,args.out)
    r=ResourceResolver(args.db,args.assets)
    if args.command=="resolve":
        return r.resolve(args.source,args.namespace,args.kind,args.id,args.variant,allow_candidate=args.allow_candidate,allow_placeholder=args.allow_placeholder)
    return r.pokemon(args.species,args.form,args.gender,args.argument,context=args.context,style=args.style,shiny=args.shiny,fallback=args.fallback)
