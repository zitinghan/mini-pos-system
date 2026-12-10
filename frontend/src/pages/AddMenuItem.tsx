import { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '../services/api';
import type { CategoryCode } from '../services/types';
import { parseSen } from '../utils/format';
import { defaultPrepGroup, label, prepGroups } from '../utils/i18n';
import { ErrorBox } from '../components/Common';

export const menuCategories = [['MAINS', '主食'], ['SNACKS', '小吃'], ['DRINKS', '饮料'], ['BEER', '啤酒']] as const;

export function AddMenuItem() {
  const client = useQueryClient();
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [category, setCategory] = useState<CategoryCode>('MAINS');
  const [price, setPrice] = useState('');
  const [station, setStation] = useState('');
  const [bottles, setBottles] = useState('1');
  const amount = parseSen(price);
  const create = useMutation({
    mutationFn: () => api('/menu/items', 'POST', {
      name, description, category_code: category, price: amount, printer_group: station || null,
      bottles_per_unit: category === 'BEER' ? Number(bottles) : 0,
    }),
    onSuccess: async () => {
      setName('');
      setDescription('');
      setPrice('');
      await client.invalidateQueries({ queryKey: ['menu'] });
    },
  });
  return <details>
    <summary>添加菜单商品</summary>
    <form className="stack" onSubmit={(event) => { event.preventDefault(); create.mutate(); }}>
      <label>商品名称<input required maxLength={120} value={name} onChange={(event) => setName(event.target.value)} /></label>
      <label>份量或说明<input maxLength={240} value={description} onChange={(event) => setDescription(event.target.value)} /></label>
      <label>分类<select value={category} onChange={(event) => setCategory(event.target.value as CategoryCode)}>
        {menuCategories.map(([code, label]) => <option key={code} value={code}>{label}</option>)}
      </select></label>
      <label>价格 (RM)<input required inputMode="decimal" value={price} onChange={(event) => setPrice(event.target.value)} /></label>
      <label>备菜组<select value={station} onChange={(event) => setStation(event.target.value)}>
        <option value="">按分类设置（{label(defaultPrepGroup[category])}）</option>
        {prepGroups.map((group) => <option key={group} value={group}>{label(group)}</option>)}
      </select></label>
      {category === 'BEER' && <label>每份瓶数<input required type="number" min={1} max={99} value={bottles} onChange={(event) => setBottles(event.target.value)} /></label>}
      <button disabled={create.isPending || !name.trim() || amount == null || amount <= 0 || amount > 1000000}>添加商品</button>
      <ErrorBox error={create.error} />{create.isSuccess && <small role="status">商品已添加</small>}
    </form>
  </details>;
}
