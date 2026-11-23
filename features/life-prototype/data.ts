export type Member = "我" | "陈予" | "小满" | "全家";
export type Item = { id: string; title: string; time: string; date: string; member: Member; category: string; done: boolean; kind: "event" | "task"; duration: number };
export const members: Member[] = ["我", "陈予", "小满", "全家"];
export const initialItems: Item[] = [
  { id: "1", title: "一起吃个慢早餐", time: "09:00", date: "2026-11-22", member: "全家", category: "家庭时光", done: true, kind: "event", duration: 60 },
  { id: "2", title: "去公园走走，收集秋天", time: "10:30", date: "2026-11-22", member: "全家", category: "户外活动", done: false, kind: "event", duration: 90 },
  { id: "3", title: "陪小满上绘画课", time: "16:00", date: "2026-11-22", member: "我", category: "孩子的事", done: false, kind: "event", duration: 60 },
  { id: "4", title: "采购本周的食材", time: "16:00", date: "2026-11-22", member: "我", category: "生活日常", done: false, kind: "task", duration: 60 },
  { id: "5", title: "一家人的周日晚餐", time: "18:30", date: "2026-11-22", member: "全家", category: "家庭时光", done: false, kind: "event", duration: 60 },
  { id: "6", title: "预约洗牙", time: "", date: "2026-11-22", member: "我", category: "照顾自己", done: false, kind: "task", duration: 30 },
  { id: "7", title: "给阳台的植物浇水", time: "", date: "2026-11-22", member: "陈予", category: "生活日常", done: false, kind: "task", duration: 15 },
  { id: "8", title: "把周末照片发给爸妈", time: "", date: "2026-11-22", member: "我", category: "家人牵挂", done: false, kind: "task", duration: 15 },
  { id: "9", title: "准备下周的校服", time: "", date: "2026-11-22", member: "陈予", category: "孩子的事", done: true, kind: "task", duration: 15 },
  { id: "10", title: "下班后，给自己留半小时", time: "18:00", date: "2026-11-23", member: "我", category: "照顾自己", done: false, kind: "event", duration: 30 },
  { id: "11", title: "接小满放学", time: "16:30", date: "2026-11-23", member: "陈予", category: "孩子的事", done: false, kind: "event", duration: 30 },
  { id: "12", title: "和爸妈视频聊天", time: "20:00", date: "2026-11-24", member: "全家", category: "家人牵挂", done: false, kind: "event", duration: 30 },
];
export const initialGroceries = [{ id: "g1", title: "牛奶", amount: "2 盒", done: false }, { id: "g2", title: "鸡蛋", amount: "1 盒", done: false }, { id: "g3", title: "牛油果", amount: "3 个", done: true }, { id: "g4", title: "鲜花", amount: "给家里一点颜色", done: false }];
