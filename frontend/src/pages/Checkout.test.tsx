import { act, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import Checkout from './Checkout';

const state = vi.hoisted(() => ({ total: 2900, prepaid: 0, hasDrafts: false, mutate: vi.fn(), mutations: [] as Array<() => unknown>, api: vi.fn() }));
const payment = vi.hoisted(() => ({ pending: false }));
vi.mock('../services/api', () => ({ api: state.api, requestKey: (key: string) => key }));
vi.mock('@tanstack/react-query', () => ({
  useQuery: () => ({ data: { total: state.total, prepaid_total: state.prepaid, item_count: 1, items: [], status: 'PAYMENT_PENDING', table: 'T05', has_drafts: state.hasDrafts }, isPending: false, isError: false }),
  useMutation: (options: { mutationFn: () => unknown }) => {
    state.mutations.push(options.mutationFn);
    return { mutate: state.mutate, isPending: payment.pending };
  },
}));
function View() { return <MemoryRouter><Checkout /></MemoryRouter>; }
beforeEach(() => { state.total = 2900; state.prepaid = 0; state.hasDrafts = false; state.mutate.mockReset(); state.mutations = []; state.api.mockReset(); payment.pending = false; });

describe('single-step QR checkout', () => {
  it('shows a spinner and prevents another submission while payment is processing', () => {
    const view = render(<View />);
    fireEvent.click(screen.getByRole('button', { name: '确认收款并清台' }));
    payment.pending = true;
    view.rerender(<View />);
    const button = screen.getByRole('button', { name: '正在收款…' });
    expect(button).toBeDisabled();
    expect(button).toHaveAttribute('aria-busy', 'true');
    expect(button.querySelector('.checkout-pay-spinner')).toBeVisible();
    fireEvent.click(button);
    expect(state.mutate).toHaveBeenCalledOnce();

    payment.pending = false;
    view.rerender(<View />);
    expect(screen.getByRole('button', { name: '确认收款并清台' })).toBeEnabled();
    expect(view.container.querySelector('.checkout-pay-spinner')).toBeNull();
  });
  it('shows paid and remaining amounts and only validates cash for the balance', () => {
    state.prepaid = 2000;
    render(<View />);
    expect(screen.getByText('已付金额').parentElement).toHaveTextContent('RM 20.00');
    expect(screen.getByText('剩余应收').parentElement).toHaveTextContent('RM 9.00');
    fireEvent.click(screen.getByRole('button', {name:'现金'}));
    fireEvent.change(screen.getByLabelText('收到现金 (RM)'), {target:{value:'10'}});
    expect(screen.getByText('应找零').parentElement).toHaveTextContent('RM 1.00');
    expect(screen.getByRole('button', {name:'确认收款并清台'})).toBeEnabled();
  });
  it('hides payment selection for full payment and restores it if an add-on increases the total', async () => {
    state.prepaid = 2900;
    const view = render(<View />);
    expect(screen.getByText('剩余应收').parentElement).toHaveTextContent('RM 0.00');
    expect(screen.queryByRole('button', {name:'二维码'})).not.toBeInTheDocument();
    expect(screen.queryByLabelText('收到现金 (RM)')).not.toBeInTheDocument();
    expect(screen.getByRole('button', {name:'确认已付款并清台'})).toBeEnabled();
    state.total = 3200;
    await act(async () => {view.rerender(<View />);});
    expect(screen.getByText('剩余应收').parentElement).toHaveTextContent('RM 3.00');
    expect(screen.getByRole('button', {name:'二维码'})).toBeVisible();
  });
  it('warns about excess prepaid money but allows settlement without collecting again', () => {
    state.prepaid = 2000;
    render(<View />);
    fireEvent.change(screen.getByLabelText('优惠后总价 (RM)'), {target:{value:'19.00'}});
    expect(screen.getByRole('alert')).toHaveTextContent('已付超过应付');
    expect(screen.getByRole('alert')).toHaveTextContent('RM 1.00');
    fireEvent.click(screen.getByRole('button', {name:'确认已付款并清台'}));
    expect(state.mutate).toHaveBeenCalledOnce();
  });
  it('defaults to QR without a checkbox or extra confirmation dialog', () => {
    render(<View />);
    expect(screen.getByRole('button', { name: /^二维码$/ })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.queryByRole('checkbox', { name: /人工核实/ })).not.toBeInTheDocument();
    expect(screen.getByRole('checkbox', { name:'打印收据（默认不打印）' })).not.toBeChecked();
    fireEvent.click(screen.getByRole('button', { name: '确认收款并清台' }));
    expect(state.mutate).toHaveBeenCalledOnce();
    expect(screen.queryByRole('button', { name: /^确认$/ })).not.toBeInTheDocument();
  });
  it('still validates cash before allowing payment', () => {
    render(<View />);
    fireEvent.click(screen.getByRole('button', { name: '现金' }));
    expect(screen.getByRole('button', { name: '确认收款并清台' })).toBeEnabled();
    for (const value of ['28.99', '0', 'abc', '1.234']) {
      fireEvent.change(screen.getByLabelText('收到现金 (RM)'), { target: { value } });
      expect(screen.getByRole('button', { name: '确认收款并清台' })).toBeDisabled();
    }
    fireEvent.change(screen.getByLabelText('收到现金 (RM)'), { target: { value: '50.00' } });
    expect(screen.getByRole('button', { name: '确认收款并清台' })).toBeEnabled();
  });
  it('uses the current unpaid balance for blank cash, including discounts and polled changes', async () => {
    state.prepaid = 2000;
    const view = render(<View />);
    fireEvent.click(screen.getByRole('button', { name: '现金' }));
    expect(screen.getByLabelText('收到现金 (RM)')).toHaveAttribute('placeholder', '9.00');
    expect(screen.getByText('应找零').parentElement).toHaveTextContent('RM 0.00');
    expect(screen.getByRole('button', { name: '确认收款并清台' })).toBeEnabled();
    state.mutations.at(-2)!();
    expect(state.api).toHaveBeenLastCalledWith(expect.any(String), 'POST', expect.objectContaining({ method: 'CASH', received: 900 }), expect.any(String));
    fireEvent.change(screen.getByLabelText('优惠后总价 (RM)'), { target: { value: '25.00' } });
    state.mutations.at(-2)!();
    expect(state.api).toHaveBeenLastCalledWith(expect.any(String), 'POST', expect.objectContaining({ received: 500, final_total: 2500 }), expect.any(String));
    state.total = 3000;
    await act(async () => { view.rerender(<View />); });
    state.mutations.at(-2)!();
    expect(state.api).toHaveBeenLastCalledWith(expect.any(String), 'POST', expect.objectContaining({ received: 1000, expected_total: 3000 }), expect.any(String));
  });
  it('uses current polled totals and retains explicit draft discard', async () => {
    const view = render(<View />);
    state.total = 3000; state.hasDrafts = true;
    await act(async () => { view.rerender(<View />); });
    expect(screen.getByRole('heading', { name: 'RM 30.00' })).toBeVisible();
    expect(screen.getByRole('button', { name: '确认收款并清台' })).toBeDisabled();
    fireEvent.click(screen.getByRole('checkbox', { name: /丢弃本桌全部草稿/ }));
    expect(screen.getByRole('button', { name: '确认收款并清台' })).toBeEnabled();
  });
  it('allows a submitted complimentary order to settle at zero', () => {
    state.total = 0;
    render(<View />);
    expect(screen.getByRole('button', { name: '确认收款并清台' })).toBeEnabled();
  });
  it('uses an entered offer for cash validation and resets it when the bill changes', async () => {
    const view = render(<View />);
    fireEvent.change(screen.getByLabelText('优惠后总价 (RM)'), { target: { value: '20.00' } });
    expect(screen.getByRole('heading', { name: 'RM 20.00' })).toBeVisible();
    fireEvent.click(screen.getByRole('button', { name: '现金' }));
    fireEvent.change(screen.getByLabelText('收到现金 (RM)'), { target: { value: '25.00' } });
    expect(screen.getByText('RM 5.00')).toBeVisible();
    expect(screen.getByRole('button', { name: '确认收款并清台' })).toBeEnabled();
    state.total = 3000;
    await act(async () => { view.rerender(<View />); });
    expect(screen.getByLabelText('优惠后总价 (RM)')).toHaveValue('30.00');
    expect(screen.getByRole('button', { name: '确认收款并清台' })).toBeDisabled();
  });
  it('rejects invalid offers, permits a full discount and restores the original amount', () => {
    render(<View />);
    for (const value of ['30.00', '-1', '1.234', '']) {
      fireEvent.change(screen.getByLabelText('优惠后总价 (RM)'), { target: { value } });
      expect(screen.getByRole('button', { name: '确认收款并清台' })).toBeDisabled();
    }
    fireEvent.change(screen.getByLabelText('优惠后总价 (RM)'), { target: { value: '0' } });
    expect(screen.getByRole('button', { name: '确认收款并清台' })).toBeEnabled();
    fireEvent.click(screen.getByRole('button', { name: '恢复原价' }));
    expect(screen.getByLabelText('优惠后总价 (RM)')).toHaveValue('29.00');
  });
});
