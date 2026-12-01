/* Shared helpers for the British Auction RFQ frontend. */
function esc(s){ return String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
function fmtDT(isoStr){
  if(!isoStr) return '—';
  const d = new Date(isoStr.endsWith('Z') ? isoStr : isoStr + 'Z');
  if(isNaN(d)) return isoStr;
  return d.toISOString().slice(0,16).replace('T',' ');
}
