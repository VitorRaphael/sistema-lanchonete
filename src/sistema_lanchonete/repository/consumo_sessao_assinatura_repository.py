from sistema_lanchonete.domain.consumo_sessao_assinatura import ConsumoSessaoAssinatura
from sistema_lanchonete.repository.base import Repository


class ConsumoSessaoAssinaturaRepository(Repository[ConsumoSessaoAssinatura]):
    modelo = ConsumoSessaoAssinatura
