import type { CategoryCode, PrepGroup } from '../services/types';

// Keep operational labels in one dictionary so a second locale can be added.
export const zh = {tables:'桌台',orders:'订单',history:'营业记录',settings:'设置',
  KITCHEN:'面档',WANTAN_MEE:'云吞面',MEE_HOON_KUEH:'面粉糕',RICE:'饭类',SNACKS:'小吃',BEVERAGE:'饮料',RECEIPT:'收银收据',COMBINED:'厨房 / 饮料',
  AVAILABLE:'空桌',OCCUPIED:'用餐中',PAYMENT_PENDING:'待结账',
  PENDING:'等待打印机',SENDING:'正在发送',SENT:'已发送至打印机',FAILED:'打印失败',UNKNOWN:'送达不确定',
  DRAFT:'草稿 · 未下单',SUBMITTED:'已下单',CANCELLED:'已取消',PAID:'已付款',
  CASH:'现金',QR:'二维码',OTHER:'其他'};
export const label=(key:string)=>zh[key as keyof typeof zh]??key;

export const prepGroups: PrepGroup[] = ['WANTAN_MEE', 'MEE_HOON_KUEH', 'RICE', 'SNACKS', 'BEVERAGE'];
export const defaultPrepGroup: Record<CategoryCode, PrepGroup> = {
  MAINS: 'WANTAN_MEE', SNACKS: 'SNACKS', DRINKS: 'BEVERAGE', BEER: 'BEVERAGE',
};

const errors:Record<string,string> = {
 'Table changed; refresh before cancelling':'桌台内容已变动，请关闭窗口后重新核对再取消。',
 'Remarks changed; refresh before saving':'备注或标记已被其他人修改，请关闭窗口后重新打开。',
 'Item already cancelled or unavailable':'此项已经取消或当前无法操作，请刷新查看。',
 'Paid orders cannot be cancelled or changed':'已有收银付款记录，不能取消或修改。',
 'Order already cancelled':'此订单已取消。',
 'Cancellation reason is required':'请选择取消原因。',
 'Idempotency key reused with different table action':'本次操作内容与上次不同，请刷新后重试。',
 'Item changed; refresh before editing':'餐点已被其他人修改，请关闭后重新打开再编辑。',
 'Item price changed; refresh before editing':'价格已变动，请关闭后重新打开再核对。',
 'Item is unavailable; only reduce quantity or edit notes':'此餐点已停售或售罄，只能减少数量或修改备注。',
 'Item cannot be edited':'此餐点当前不能修改。',
 'Idempotency key reused with different item edit':'修改请求与上次不同，请刷新后重试。',
 'Idempotency key reused with different order notes':'此订单已经提交，整单备注与上次不同。',
 'Select an installed Windows receipt printer':'请选择当前主机已安装的收银热敏打印机。',
 'Incompatible modifier selections':'所选定制项目不能同时使用，请调整选项。',
 'Choose only one price variant':'请选择一种温度或包装。',
 'Only complimentary items may have a zero price':'只有免费项目可以设置为零元。',
 'Plain water must remain complimentary':'白开水必须保持免费。',
 'Complimentary customizations must remain free':'免费定制不能设置加价。',
 'Only optional customizations can be configured here':'此处只可配置可选定制项目。',
 'Conflicts must refer to other customizations of this item':'不兼容规则必须选择同一菜品的其他定制项目。',
 'Cannot pay an empty table':'空桌不能收款，请先确认下单。',
 'Base price must be positive; modifier surcharges may be zero':'菜品基础价格必须大于零，选项加价可以为零。',
 'Session expired; please sign in':'登录已过期，请重新登录。',
 'Cashier/admin permission required':'此操作需要管理员或收银员权限。',
 'Use the setup token configured on the server':'设置令牌不正确，请联系部署人员。',
 'Administrator already configured':'管理员已设置，请使用现有账户登录。',
 'Incorrect name or PIN':'员工名称或 PIN 不正确。',
 'Too many login attempts; wait five minutes':'登录尝试过多，请等待五分钟。',
 'Account temporarily locked; wait five minutes':'账户暂时锁定，请等待五分钟。',
 'User name already exists':'员工名称已存在，请换一个名称。',
 'Table session is closed':'此桌已结束，请返回桌台页面。',
 'Checkout in progress; cashier must resume ordering first':'此桌正在结账，请让收银员选择“继续加单”。',
 'Checkout in progress':'此桌正在结账，暂时不能加单。',
 'This draft belongs to another staff member':'此草稿属于其他员工，请联系该员工或管理员。',
 'Batch is no longer a draft':'此订单已处理，请刷新查看。',
 'Cannot submit an empty order':'请先添加菜品。',
 'Bill changed; refresh before collecting payment':'账单已更新，请重新核对金额后收款。',
 'Unsubmitted drafts exist; submit or explicitly discard them':'仍有未下单草稿，请先下单或确认丢弃。',
 'Insufficient cash':'收到的现金不足。',
 'Job is already queued or sending':'该任务正在排队或发送，请稍候。',
 'Another attempt for this batch is already queued':'该订单已有重印任务，请勿重复操作。',
 'Database busy or unavailable; retry the same request key':'服务器暂时繁忙，请稍后在当前页面重试。',
 'Concurrent update conflicts with current state; refresh and retry':'其他设备已更新此订单，请刷新后重试。',
 'Submitted items must be paid before closing':'请先收取已下单菜品的费用。',
 'Printer must use a private LAN IP address':'请输入打印机的店内局域网 IP 地址。',
 'Unknown text encoding':'不支持此文字编码，请检查设置。',
 'Simulated connection failure; no bytes sent':'模拟连接失败，订单尚未发送至打印机。',
 'Simulated uncertain delivery; verify with kitchen':'模拟送达不确定，请先与厨房核对后再决定是否重印。',
 'Worker interrupted or delivery timed out; verify with kitchen before reprinting':'打印服务曾中断，请与厨房核对后再决定是否重印。',
};
export const translateError=(message:string)=>errors[message]??message;
