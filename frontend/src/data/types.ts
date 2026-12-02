/** 工作台的记录、分页结果与操作回执。 */

export type EntryRow = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  [field: string]: string | number | boolean
}

export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  /** 动作执行前需要补一句说明（作为 remark 上报）时的提示语。 */
  actionPrompts?: Record<string, string>
  hold?: { action: string; source: string; match_field: string; source_status: string; message: string } | null
  metrics: string[]
}

/** 面板验收按装机范围检索到的功率采样。 */
export type SampleRow = {
  登记编号: string
  航标编号: string
  板体编号: string
  装机期: string
  太阳能板功率: string
  测试时刻: string
  天气: string
  status: string
  可用于验收: boolean
  占用引用单: string
}

export type PageResult = {
  items: EntryRow[]
  total: number
  page: number
  size: number
}

export type ActionResult = {
  ok: boolean
  message: string
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}
