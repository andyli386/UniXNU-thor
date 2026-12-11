use std::{collections::BTreeMap, env, path::Path};
use macos_unifiedlogs::{log_entry::ItemsData,logarchive::visit_logarchive_tracev3_files};
fn main() {
    let args: Vec<_> = env::args().skip(1).collect();
    let boot = &args[0];
    let archive = Path::new(&args[1]);
    let paths: Vec<_> = args[2..].iter().map(String::as_str).collect();
    let mut groups: BTreeMap<(u64, String, String, String), (u64, i64, i64)> = BTreeMap::new();
    let mut totals: BTreeMap<usize, (u64, i64, i64)> = BTreeMap::new();
    let terms = ["pxcreatecontext","pxpixelsizeareaiszero","astc","tungsten","thumbnail","snapshot","splashboard","decode","corrupt","stride","iosurface","app exit","jetsam","terminated","termination","exit status","kill","watchdog","wakeups","abort","luminosity","framebuffer","splashboard","unresponsive","rendering","animation"];
    visit_logarchive_tracev3_files(archive,&paths,|i,e| {
        if !e.boot_uuid.to_string().eq_ignore_ascii_case(boot) {return;}
        let t=e.timestamp().timestamp_micros();
        let total=totals.entry(i).or_insert((0, i64::MAX, i64::MIN));
        total.0+=1;total.1=total.1.min(t);total.2=total.2.max(t);
        let raw=match &e.items {ItemsData::Regular{data,..}|ItemsData::Trace{data}=>*data,_=>&[]};
        let sub=e.subsystem.unwrap_or(""); let cat=e.category.unwrap_or("");
        let data=String::from_utf8_lossy(raw).to_ascii_lowercase();
        let pid_photo=e.pid==313||e.pid==509;
        let app_ref=data.contains("com.apple.mobileslideshow");
        if !pid_photo && !app_ref {return;}
        let message=e.format_string.unwrap_or("");
        let inspect=format!("{sub} {cat} {message} {data}").to_ascii_lowercase();
        let tags=terms.iter().copied().filter(|q|inspect.contains(q)).collect::<Vec<_>>().join(",");
        if app_ref && matches!(e.pid, 5|6) && (data.contains("termination") && data.contains("kill") || data.contains("remov") && data.contains("switcher")) {
            for s in raw.split(|b|!(32..127).contains(b)) {
                if s.len()>=4 { let text=String::from_utf8_lossy(s); if text.len() < 1200 {println!("lifecycle\t{t}\t{}\t{}\t{text}", e.pid, cat);} }
            }
        }
        let class=if pid_photo{"own"}else{"ref"};
        let key=(e.pid,format!("{class}/{sub}"),cat.to_owned(),tags);
        let rec=groups.entry(key).or_insert((0,i64::MAX,i64::MIN));
        rec.0+=1;rec.1=rec.1.min(t);rec.2=rec.2.max(t);
    }).unwrap();
    for (i,(count,min,max)) in totals {println!("file\t{}\t{count}\t{min}\t{max}",paths[i]);}
    for ((pid,sub,cat,terms),(count,min,max)) in groups {println!("group\t{pid}\t{sub}\t{cat}\t{terms}\t{count}\t{min}\t{max}");}
}
